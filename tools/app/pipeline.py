"""vid2hkx pipeline engine: one video in, one ready-to-install OAR animation mod out.

Shared by the GUI (gui.py) and the command line (vid2hkx_cli.py), so a job behaves identically whichever way it's
started. A job is a plain dict (saved as job.json in the output, so it can be re-run exactly). Steps:
  1 prepare  copy/trim the video into a space-free work folder (ffmpeg)
  2 body     FAB fab-video (FAB venv)                         -> body.pkl
  3 hands    FAH fah-video (FAH venv), optional               -> hands.pkl
  4 retarget tools/retarget.py, once per body (male/female)   -> <anim>_<body>.xml (+ preview mp4)
  5 checks   per-bone max step, foot drift reported; blockers stop the job
  6 convert  hkxc -> 64-bit SE .hkx
  7 package  OAR mod folder (+ optional loose files), meta, README, job.json, log
  8 extras   optional Blender LE export
"""
import copy
import datetime
import json
import os
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
PROJECT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

CONFIG_PATH = os.path.join(HERE, "config.json")
DEFAULT_CONFIG = {
    "toolchain_root": r"D:\vid2hkx",
    "skeleton_xml": os.path.join(PROJECT, "reference", "skeleton", "xpmse", "latest-hdt", "male", "skeleton.xml"),
    "hkxc": os.path.join(TOOLS, "serde-hkx", "2.0.0", "hkxc.exe"),
}

DEFAULT_JOB = {
    "video": "",                 # input video (any path; spaces are fine)
    "output_dir": "",            # where the mod folder is written
    "mod_name": "",              # default: from the video name
    "anim_name": "",             # internal animation name, default: from the video name
    "bodies": ["male", "female"],
    "target_file": "mt_idle.hkx",  # which game animation the OAR submod replaces
    "oar_priority": 2000000000,
    "oar_conditions": "everyone",  # everyone | player | npcs
    "write_loose_files": False,    # also put the file at the vanilla path (only seen if no OAR replacer wins)
    "trim_start": 0.0,           # seconds
    "trim_end": 0.0,             # seconds, 0 = to the end
    "fingers": True,             # run FAH (fingers + hand orientation)
    "loop_blend": 0.5,           # seconds eased into frame 0 (looping animations)
    "foot_lock": True,
    "airborne": True,            # keep jumps
    "hand_contact": True,        # hand-to-head contact IK
    "hand_orient": True,         # hand orientation from FAH
    "preview": True,             # skeleton preview video
    "blender_le": False,         # also export 32-bit LE copies for Blender (tools/blender)
    "fps": 30.0,
    "tweaks": {                  # manual adjustment, per body; None = the body preset's value
        "male": {"floor": None, "ratio": None, "ua_cancel": None, "hinge_max_deg": None},
        "female": {"floor": None, "ratio": None, "ua_cancel": None, "hinge_max_deg": None},
    },
    "reuse_tracking": True,      # same video + trim as the last run in this output: skip FAB/FAH (seconds, not minutes)
    "max_step_block": 45.0,      # deg/frame on any bone: stop the job (a flip)
    "max_step_warn": 25.0,       # deg/frame: warn (fine for spins)
}

STEPS = ["prepare", "body", "hands", "retarget", "checks", "convert", "package", "extras"]


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8-sig") as f:   # -sig: Windows PowerShell 5.1 writes a BOM
            cfg.update(json.load(f))
    root = cfg["toolchain_root"]
    cfg.setdefault("fab_venv", os.path.join(root, ".venv"))
    cfg.setdefault("fah_venv", os.path.join(root, ".venv-fah"))
    cfg.setdefault("ffmpeg_bin", os.path.join(root, "tools", "ffmpeg", "bin"))
    return cfg


def new_job(**kw):
    job = copy.deepcopy(DEFAULT_JOB)
    for k, v in kw.items():
        job[k] = v
    return job


def safe_name(s):
    keep = "".join(c if c.isalnum() or c in "_-" else "_" for c in s)
    return "_".join(p for p in keep.split("_") if p)[:60] or "anim"


class Cancelled(Exception):
    pass


class Job:
    """Runs one job. log(msg) and progress(step_index, step_name, fraction) are callbacks (GUI or console)."""

    def __init__(self, job, log=print, progress=None, config=None):
        self.job = job
        self.cfg = config or load_config()
        self._log_cb = log
        self._progress_cb = progress or (lambda *a: None)
        self._cancel = threading.Event()
        self._proc = None
        self.result = {}

    # ---------- plumbing ----------
    def log(self, msg):
        line = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}"
        self._log_cb(line)
        if getattr(self, "_logfile", None):
            self._logfile.write(line + "\n")
            self._logfile.flush()

    def cancel(self):
        self._cancel.set()
        if self._proc and self._proc.poll() is None:
            self._proc.kill()

    def _check_cancel(self):
        if self._cancel.is_set():
            raise Cancelled()

    def _env(self, fah=False):
        e = dict(os.environ)
        root = self.cfg["toolchain_root"]
        e["HF_HOME"] = os.path.join(root, "cache", "hf")
        e["PATH"] = self.cfg["ffmpeg_bin"] + os.pathsep + e.get("PATH", "")
        if fah:
            e["FAH_HOME"] = os.path.join(root, "cache", "fah")
            e["FAH_SAM3D"] = os.path.join(root, "cache", "fab", "sam-3d-body-dinov3")
            e["MANO_DIR"] = os.path.join(root, "cache", "fah", "mano")
            e["TORCHDYNAMO_DISABLE"] = "1"          # no Triton on Windows
            e["PATH"] = os.path.join(self.cfg["fah_venv"], "Scripts") + os.pathsep + e["PATH"]
        else:
            e["FAB_HOME"] = os.path.join(root, "cache", "fab")
            e["PATH"] = os.path.join(self.cfg["fab_venv"], "Scripts") + os.pathsep + e["PATH"]
        e["PYTHONIOENCODING"] = "utf-8"
        return e

    def _run(self, args, env, label):
        self.log(f"{label}: " + " ".join(f'"{a}"' if " " in str(a) else str(a) for a in args))
        try:
            self._proc = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                          encoding="utf-8", errors="replace",
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except PermissionError as e:
            # seen with Norton on a fresh install: it holds new .exe files while it scans them
            raise RuntimeError(f"{label}: Windows refused to start {os.path.basename(str(args[0]))} ({e}). "
                               "This is usually antivirus scanning a newly installed program. Wait a minute "
                               "(or allow it in your antivirus) and press 'Process video' again.") from e
        tail = []
        for line in self._proc.stdout:
            line = line.rstrip()
            if line:
                tail = (tail + [line])[-40:]
                if any(k in line for k in ("[fab-video]", "frames, median", "results ->", "Error", "error")):
                    self.log("   " + line)
        code = self._proc.wait()
        self._check_cancel()
        if code != 0:
            raise RuntimeError(f"{label} failed (exit {code}). Last output:\n" + "\n".join(tail[-15:]))

    def _step(self, i, frac=0.0):
        self._check_cancel()
        self._progress_cb(i, STEPS[i], frac)

    # ---------- the job ----------
    def run(self):
        j = self.job
        if not j.get("video") or not os.path.exists(j["video"]):
            raise ValueError("Pick a video file first.")
        if not j.get("output_dir"):
            raise ValueError("Pick an output folder first.")
        base = safe_name(os.path.splitext(os.path.basename(j["video"]))[0])
        mod = j.get("mod_name") or f"vid2hkx - {base}"
        anim = safe_name(j.get("anim_name") or base)
        out_mod = os.path.join(j["output_dir"], mod)
        work = os.path.join(j["output_dir"], "_vid2hkx_work", anim)
        # Windows MAX_PATH (260): the OAR tree is deep, so check the longest file now, not after minutes of tracking
        deepest = os.path.join(os.path.abspath(out_mod), "meshes", "actors", "character", "animations",
                               "OpenAnimationReplacer", safe_name(mod), f"{int(j['oar_priority'])}_{anim}",
                               "female", j.get("target_file") or "mt_idle.hkx")
        if len(deepest) > 259:
            raise ValueError(f"The output folder path is too long for Windows ({len(deepest)} of 259 characters "
                             "for the deepest file). Pick a shorter output folder (e.g. D:\\AR27_mods) or a "
                             "shorter mod name.")
        os.makedirs(out_mod, exist_ok=True)
        os.makedirs(work, exist_ok=True)
        self._logfile = open(os.path.join(out_mod, "vid2hkx_log.txt"), "a", encoding="utf-8")
        t0 = time.time()
        try:
            self.log(f"=== vid2hkx job '{anim}' -> {out_mod}")
            with open(os.path.join(out_mod, "job.json"), "w", encoding="utf-8") as f:
                json.dump(j, f, indent=2)
            # retarget runs in this process: it needs FAB_HOME (SMPL) and the FAB repo (SMPL loader)
            os.environ["FAB_HOME"] = os.path.join(self.cfg["toolchain_root"], "cache", "fab")
            os.environ["FAB_REPO"] = os.path.join(self.cfg["toolchain_root"], "FAB")
            import retarget as rt
            rt.FAB_REPO = os.environ["FAB_REPO"]
            # tracking reuse: FAB/FAH take minutes, retarget seconds. If the same video + trim was already tracked
            # in this work folder, reuse it, so slider tweaks re-run in seconds.
            src = {"video": os.path.abspath(j["video"]), "mtime": os.path.getmtime(j["video"]),
                   "trim": [j.get("trim_start", 0.0), j.get("trim_end", 0.0)]}
            src_file = os.path.join(work, "source.json")
            reuse = False
            if j.get("reuse_tracking", True) and os.path.exists(src_file):
                with open(src_file, encoding="utf-8") as f:
                    reuse = json.load(f) == src
            # 1 prepare
            self._step(0)
            clip = os.path.join(work, "clip.mp4")
            if reuse and os.path.exists(clip):
                self.log("prepare: same video and trim as last time; reusing the tracking results")
            else:
                for stale in ("clip.mp4", "body.pkl", "hands.pkl", "source.json"):
                    if os.path.exists(os.path.join(work, stale)):
                        os.remove(os.path.join(work, stale))
                reuse = False
            args = [os.path.join(self.cfg["ffmpeg_bin"], "ffmpeg.exe"), "-y", "-loglevel", "error"]
            if j.get("trim_start", 0) > 0:
                args += ["-ss", f"{j['trim_start']:.3f}"]
            args += ["-i", j["video"]]
            if j.get("trim_end", 0) > 0:
                args += ["-t", f"{max(0.1, j['trim_end'] - j.get('trim_start', 0)):.3f}"]
            args += ["-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", clip]
            if not reuse:
                self._run(args, self._env(), "prepare")
                with open(src_file, "w", encoding="utf-8") as f:
                    json.dump(src, f)
            # 2 body
            self._step(1)
            body_pkl = os.path.join(work, "body.pkl")
            if reuse and os.path.exists(body_pkl):
                self.log("FAB (body): reused")
            else:
                fab = os.path.join(self.cfg["fab_venv"], "Scripts", "fab-video.exe")
                self._run([fab, clip, "--no-render", "--results", body_pkl, "--eager", "--tracker", "oc"],
                          self._env(), "FAB (body)")
            # 3 hands
            self._step(2)
            hands_pkl = None
            if j.get("fingers", True):
                hands_pkl = os.path.join(work, "hands.pkl")
                if reuse and os.path.exists(hands_pkl):
                    self.log("FAH (hands): reused")
                else:
                    fah = os.path.join(self.cfg["fah_venv"], "Scripts", "fah-video.exe")
                    self._run([fah, clip, "--no-render", "--results", hands_pkl], self._env(fah=True), "FAH (hands)")
            else:
                self.log("hands: skipped (fingers off)")
            # 4 retarget + 5 checks
            self._step(3)
            built = {}
            for bi, body in enumerate(j.get("bodies") or ["male"]):
                self._step(3, bi / max(1, len(j["bodies"])))
                tw = (j.get("tweaks") or {}).get(body) or {}
                names, parents, out_t, out_q, info = rt.retarget(
                    body_pkl, self.cfg["skeleton_xml"], j.get("fps", 30.0), j.get("loop_blend", 0.0),
                    foot_lock=j.get("foot_lock", True), airborne=j.get("airborne", True),
                    hand_ik=j.get("hand_contact", True), hands_pkl=hands_pkl,
                    hand_orient=j.get("hand_orient", True), body=body, tweaks=tw)
                xml = os.path.join(work, f"{anim}_{body}.xml")
                rt.write_anim(xml, out_t, out_q, j.get("fps", 30.0))
                chk = rt.check(names, parents, out_t, out_q, j.get("fps", 30.0))
                self._step(4)
                msg = (f"{body}: {info['frames_out']} frames, {info['duration']:.1f} s | max step "
                       f"{chk['max_step_deg']:.1f} deg/frame ({chk['max_step_bone']}) | {info.get('body', '')}")
                self.log(msg)
                if chk["max_step_deg"] > j.get("max_step_block", 45.0):
                    raise RuntimeError(f"{body}: a bone jumps {chk['max_step_deg']:.0f} deg in one frame "
                                       f"({chk['max_step_bone']}). That's a flip; not exporting. Try trimming the "
                                       f"clip around the problem, or turn off FAH hand orientation.")
                if chk["max_step_deg"] > j.get("max_step_warn", 25.0):
                    self.log(f"   WARNING: fast motion ({chk['max_step_deg']:.0f} deg/frame). Fine for spins; "
                             f"check the preview.")
                built[body] = (xml, info, chk)
                if j.get("preview", True) and bi == 0:
                    pv = os.path.join(out_mod, f"{anim}_preview.mp4")
                    rt.preview(pv, names, parents, out_t, out_q, j.get("fps", 30.0), clip)
                    self.log(f"preview: {pv}")
            # 6 convert + 7 package
            self._step(5)
            oar_root = os.path.join(out_mod, "meshes", "actors", "character", "animations", "OpenAnimationReplacer",
                                    safe_name(mod))
            sub = os.path.join(oar_root, f"{int(j['oar_priority'])}_{anim}")
            for body, (xml, info, chk) in built.items():
                hkx = os.path.join(work, f"{anim}_{body}.hkx")
                self._run([self.cfg["hkxc"], "convert", "-i", xml, "-o", hkx, "-v", "amd64"], self._env(), "convert")
                self._step(6)
                dst = os.path.join(sub, body, j["target_file"])
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(hkx, dst)
                if j.get("write_loose_files"):
                    loose = os.path.join(out_mod, "meshes", "actors", "character", "animations", body, j["target_file"])
                    os.makedirs(os.path.dirname(loose), exist_ok=True)
                    shutil.copy2(hkx, loose)
                self.result.setdefault("hkx", {})[body] = dst
            self._write_oar_configs(oar_root, sub, mod, anim, j)
            self._write_readme(out_mod, mod, anim, j, built)
            # 8 extras
            self._step(7)
            if j.get("blender_le"):
                hk = [os.path.join(work, f"{anim}_{b}.hkx") for b in built]
                self._run([sys.executable, "-I", os.path.join(TOOLS, "blender", "export_for_blender.py"),
                           os.path.join(out_mod, "_for_blender")] + hk, self._env(), "Blender export")
            self._progress_cb(len(STEPS), "done", 1.0)
            self.result.update(mod_dir=out_mod, work_dir=work, seconds=round(time.time() - t0))
            self.log(f"=== DONE in {self.result['seconds']} s. Install the folder '{mod}' as a mod "
                     f"(MO2: copy it into mods, or zip it), then RUN PANDORA.")
            return self.result
        except Cancelled:
            self.log("=== CANCELLED")
            raise
        except Exception as e:
            self.log(f"=== FAILED: {e}")
            raise
        finally:
            self._logfile.close()
            self._logfile = None

    def _write_oar_configs(self, oar_root, sub, mod, anim, j):
        with open(os.path.join(oar_root, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"name": mod, "author": "vid2hkx", "description": f"Made with vid2hkx from a video ({anim})."}, f,
                      indent=4)
        player = {"condition": "IsActorBase", "requiredVersion": "1.0.0.0",
                  "Actor base": {"pluginName": "Skyrim.esm", "formID": "7"}}
        conds = {"everyone": [], "player": [player], "npcs": [dict(player, negated=True)]}[j.get("oar_conditions", "everyone")]
        with open(os.path.join(sub, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"name": anim, "priority": int(j["oar_priority"]), "interruptible": True, "conditions": conds},
                      f, indent=4)

    def _write_readme(self, out_mod, mod, anim, j, built):
        lines = [f"{mod}", "=" * len(mod), "",
                 f"Made with vid2hkx on {datetime.date.today()} from: {os.path.basename(j['video'])}",
                 f"Replaces: {j['target_file']} (via Open Animation Replacer, priority {j['oar_priority']}, "
                 f"conditions: {j.get('oar_conditions', 'everyone')})",
                 "Bodies: " + ", ".join(built), "",
                 "Install: install this folder with your mod manager, then RUN PANDORA (or Nemesis) and restart.",
                 "Requires: Skyrim SE/AE, XP32 Maximum Skeleton (XPMSSE), Open Animation Replacer.", "",
                 "Licences: animations generated with FAB/FAH model outputs, which are licensed for research and",
                 "NON-COMMERCIAL use only. Don't sell or paywall this. No adult content. You must have the rights",
                 "to the source video and consent from the people in it."]
        with open(os.path.join(out_mod, "README_vid2hkx.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(out_mod, "meta.ini"), "w", encoding="utf-8") as f:
            f.write(f"[General]\ngameName=SkyrimSE\nmodid=0\nversion=\ncomments=Made with vid2hkx ({anim})\n")
