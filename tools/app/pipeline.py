"""vid2hkx pipeline engine: one video in, one ready-to-install OAR animation mod out.

Shared by the GUI (gui.py) and the command line (vid2hkx_cli.py), so a job behaves identically whichever way it's
started. A job is a plain dict (saved as job.json in the work folder, so it can be re-run exactly). Steps:
  1 prepare  copy/trim the video into a space-free work folder (ffmpeg)
  2 body     FAB fab-video (FAB venv)                         -> body.pkl
  3 hands    FAH fah-video (FAH venv), optional               -> hands.pkl
  4 retarget tools/retarget.py, once per body (male/female)   -> <anim>_<body>.xml (+ preview mp4)
  5 checks   per-bone max step, foot drift reported; blockers stop the job
  6 convert  hkxc -> 64-bit SE .hkx
  7 package  OAR mod folder (+ optional loose files), meta, README; job.json, log, previews stay in the work folder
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
    "source_anim": "",           # Edit animation tab (output "edit"): the animation to edit (.hkx / .xml; animfile.py)
    "glb_animation": "",         # Edit animation tab, a .glb with several animations (Blender actions): which one
    "glb_export": "",            # Edit animation tab, "Export .glb...": write the edited animation to this .glb only
    "edit_as": "animation",      # Edit animation tab: save as plain .hkx files (animation), an OAR mod (oar) or an
                                 # OStim scene (ostim: the characters below, people only)
    "edit_actors": [],           # Edit animation tab, Import .glb... with several files: the characters, each
                                 # {body, skeleton (custom), meshes (custom), files [{path, anim}]}; a character's
                                 # files play one after the other (animfile.join). Empty: the File box (source_anim)
    "output_dir": "",            # where the mod folder is written
    "mod_name": "",              # default: from the video name
    "anim_name": "",             # internal animation name, default: anim_<8 hex> (never the video's name)
    "bodies": ["male", "female"],
    "target_file": "mt_idle.hkx",  # which game animation the OAR submod replaces
    "oar_priority": 2000000000,
    "oar_conditions": "everyone",  # everyone | player | npcs
    "write_loose_files": False,    # also put the file at the vanilla path (only seen if no OAR replacer wins)
    "vanilla_replace": False,      # Animation tab: also place the files at the vanilla path (loose)
    "make_zip": False,
    "cut_start": 0.0,             # seconds: cut the made animation (no re-tracking); 0 = from the start
    "cut_end": 0.0,               # seconds of the uncut animation; 0 = to the end
    "hold_start": 0.0,            # seconds the first pose is held before the motion starts
    "hold_end": 0.0,              # seconds the last pose is held after the motion ends
    "hold_breathe": True,         # breathe gently during the holds (spine), instead of a statue
    "back_to_start": False,       # ease the end (the held last pose, else the last loop_blend s) into the opening pose
    "chain_from": [],             # animations this one continues: it starts exactly where they end (one per actor)
    "chain_into": [],             # animations this one leads into: it ends exactly where they start
    "chain_blend": 0.5,           # seconds the clip eases from / into their pose (adjust.apply_chain)
    "seat_lock": True,             # OStim, 2+ people: someone sitting on the ground keeps the seat (no tracker slide)
    "partner_spacing": True,       # OStim, 2+ people: keep the actors' spines from passing through each other
    "partner_hands": True,         # OStim, 2+ people: hands that nearly meet are pulled into a hold
    "match": {"on": False, "start": 0.0, "end": 0.0, "hit": None, "hit_game": None, "in_place": True,
              "face_forward": True},   # Animation / OAR: fit the game's own version of target_file (gameanims.py):
                                   # seconds of the tracked clip; hit = the impact moment; hit_game = override the game's
    "skeleton": {"profile": "human", "path": "", "anim_dir": "", "creature_video": False},   # Animation / OAR: human | werewolf | vampirelord
                                   # | custom (path = the race's skeleton.hkx / .xml); tools/app/skeletons.py
    "studio": {"on": False, "mirror": True, "actors": [{}, {}]},  # Studio: per-bone fine-tuning for actors 1-2,
                                   # {bone name: [x, y, z]}: deg (turn), NPC COM in cm (move); retarget.studio_apply
    "partner_offset": {"on": False, "distance": 0.0, "side": 0.0, "up": 0.0, "actors": []},  # OStim: the user's own
                                   # positions, cm: distance + further / - closer, side + to actor 1's right (pair of
                                   # actors 1-2); actors: [[x right in the video, y toward the camera, z up] per actor];
                                   # up: old jobs (actor 2 up; the window turns it into actor 2's z)
    "trim_start": 0.0,           # seconds
    "trim_end": 0.0,             # seconds, 0 = to the end
    "fingers": True,             # run FAH (fingers + hand orientation)
    "level": "auto",             # which way is up: auto (flat feet, else camera) | camera (as filmed) | upright
    "loop_blend": 0.5,           # seconds eased into frame 0 (looping animations)
    "foot_lock": True,
    "airborne": True,            # keep jumps
    "hand_contact": True,        # hand-to-head contact IK
    "hand_orient": True,         # hand orientation from FAH
    "preview": True,             # skeleton preview video
    "blender_le": False,         # also export for Blender: .glb (glTF) + the older 32-bit LE copies (tools/blender)
    "fps": 30.0,
    "tweaks": {                  # manual adjustment, per body; None = the body preset's value
        "male": {"floor": None, "ratio": None, "ua_cancel": None, "hinge_max_deg": None},
        "female": {"floor": None, "ratio": None, "ua_cancel": None, "hinge_max_deg": None},
    },
    "person": None,              # multi-person clips: which person (FAB track id, see people.json); None = the only one
    "output": "oar",             # animation = plain .hkx files | oar = OAR mod | ostim = OStim scene (1-5 people)
                                 # | edit = edit an animation you already have (source_anim; no video)
    "person_sex": {},            # {"<track id>": "male" | "female" | "skip"}: OStim actor sex + body preset
    "person_actor": {},          # {"<track id>": 1-based OStim actor number} (default: men first, left to right)
    "person_any": {},            # {"<track id>": true}: that OStim role can be played by either sex
    "person_ignore": [],         # track ids unticked in the window: left out everywhere (a crowd, a dance club)
    "video_b": "",               # Second angle tab: the same scene from another camera (same trim as the video)
    "match_b": {},               # {"<video B track id>": "<video A track id>" | "skip"}: who is who in video B
    "person_ignore_b": [],       # video B track ids unticked in the window
    "more_cameras": False,       # Camera angles tab: cameras 3-5 as well (ticked in the window)
    "more_views": [],            # cameras 3-5: [{"video": path, "match": {id: A id | "skip"}, "ignore": [ids]}]
    "builder": None,             # Pack builder tab (output "builder"): the plan, see pack_builder.py (hub icon, series)
    "scene_name": "",            # OStim scene display name (default: from the video name)
    "ostim_intent": "platonic",  # OStimNet intent (scene tag), typed by the user; commas = several
    "ostim_description": "",     # OStimNet/SkyrimNet scene description (blank = automatic)
    "reuse_tracking": True,      # same video + trim as the last run in this output: skip FAB/FAH (seconds, not minutes)
    "max_step_block": 45.0,      # deg/frame on any bone: stop the job (a flip)
    "max_step_warn": 25.0,       # deg/frame: warn (fine for spins)
}

STEPS = ["prepare", "body", "hands", "retarget", "checks", "convert", "package", "extras"]
SECOND = "_angle2"           # video B's work folder: <work>_angle2 (camera n: <work>_angle<n>)
MAX_CAMERAS = 5             # Camera angles tab: the first video + up to 4 more


SIGNUPS = [  # (name, file under toolchain_root, needed only with fingers on, where users get it)
    ("SMPL (body model)", os.path.join("cache", "fab", "body_models", "smpl", "SMPL_NEUTRAL.pkl"), False,
     "smpl.is.tue.mpg.de"),
    ("SAM 3D Body", os.path.join("cache", "fab", "sam-3d-body-dinov3", "model_config.yaml"), False,
     "huggingface.co/facebook/sam-3d-body-dinov3"),
    ("MANO (hand model)", os.path.join("cache", "fah", "mano", "MANO_RIGHT.pkl"), True, "mano.is.tue.mpg.de"),
]


def missing_signups(cfg=None, fingers=True):
    """The sign-up downloads not set up yet in this install: [(name, site)]. Empty = ready to convert videos."""
    cfg = cfg or load_config()
    root = cfg["toolchain_root"]
    return [(n, site) for n, rel, hands, site in SIGNUPS
            if (fingers or not hands) and not os.path.exists(os.path.join(root, rel))]


def signups_text(missing):
    lines = "\n".join(f"  - {n} ({site})" for n, site in missing)
    return ("AR27 still needs these free sign-up downloads before it can convert videos:\n" + lines +
            "\n\nDownload them, then run install.bat again (in your AR27 folder): it finds them in your "
            "Downloads folder and sets them up. Step by step: README_INSTALL.md.")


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


class NeedChoice(Exception):
    """The job needs a choice from the user (who to convert, or each person's sex). The tracking is saved, so the
    re-run after the choice skips straight past it."""


class NeedPerson(NeedChoice):
    """More than one person in the clip and the job doesn't say which one. The tracking is saved, so after the user
    picks (GUI: click them in the preview; CLI: --person ID) the re-run skips straight past it."""

    def __init__(self, people, people_json, preview_png):
        self.people, self.people_json, self.preview_png = people, people_json, preview_png
        lst = ", ".join(f"{i + 1} = person {p['id']} ({p['coverage']:.0%} of the clip)" for i, p in enumerate(people))
        super().__init__(f"{len(people)} people found in this video: {lst}. Pick the one to convert "
                         f"(click them in the preview, or --person ID), then process again; the tracking is reused.")


class NeedSex(NeedChoice):
    """OStim scene: every person needs a choice: male, female (OStim's intendedSex, and the body preset) or left
    out, so a male who dips a female in a dance isn't swapped with her."""

    def __init__(self, people, people_json, preview_png, missing):
        self.people, self.people_json, self.preview_png, self.missing = people, people_json, preview_png, missing
        lst = ", ".join(f"{p['label']} (person {p['id']})" for p in missing)
        super().__init__(f"Mark each person male, female or left out for the OStim scene (missing: {lst}). In the "
                         f"window: the M / F / - buttons under the preview; CLI: --sex ID=male,ID=female,ID=skip. "
                         f"The tracking is reused.")


class NeedMatch(NeedChoice):
    """Camera angles: every person in another camera's video needs a match: which person from the first video they
    are (or not in the scene). camera: 2-5."""

    def __init__(self, people, people_json, preview_png, missing, camera=2):
        self.people, self.people_json, self.preview_png, self.missing = people, people_json, preview_png, missing
        self.camera = camera
        lst = ", ".join(f"{p['label']} (person {p['id']})" for p in missing)
        cli = "--match B_ID=A_ID,B_ID=skip" if camera == 2 else f"--match{camera} ID=A_ID,ID=skip"
        super().__init__(f"Camera {camera}: for each person in its video, choose which person from the first video "
                         f"they are (missing: {lst}). In the window: switch the preview to camera {camera} and use the "
                         f"boxes under it; CLI: {cli}. The tracking is reused.")


def match_b(people_a, order, people_b, match):
    """Second angle: (pairs {A id: B id}, B people still unmatched, problem or None). people_*: [{id, label}];
    order: the A ids in the scene; match: {B id: A id or "skip"}."""
    unmatched = [p for p in people_b if str(match.get(p["id"], "")) == ""]
    if unmatched:
        return None, unmatched, None
    pairs, label_a = {}, {p["id"]: p["label"] for p in people_a}
    for p in people_b:
        m = match[p["id"]]
        if m == "skip":
            continue
        a = int(m)
        if a not in order:
            return None, [], (f"Second video person {p['label']} is matched to first-video person "
                              f"{label_a.get(a, a)}, who isn't in the scene (marked - or unticked). Match them to "
                              f"someone in the scene, or to 'not in the scene'.")
        if a in pairs:
            return None, [], (f"Two people in the second video are matched to the same person ({label_a.get(a, a)}) "
                              f"from the first video.")
        pairs[a] = p["id"]
    if not pairs:
        return None, [], "Match at least one person in the second video to someone from the first video."
    return pairs, [], None


MAX_OSTIM_ACTORS = 5          # from video (request, 2026-12-07; FAB itself has no limit); more than 2 works but tracking
                              # overlaps more, and OStim has 5-person standing poses only for MMMMF and MFFFF
MAX_CHARACTERS = 6            # Edit animation tab: imported characters (and the Studio's actors, adjust.STUDIO_ACTORS)


def ostim_cast(people, sex, actor=None):
    """Who plays which OStim actor. people: [{id, label}]; sex: {id: "male" | "female" | "skip"}; actor: optional
    {id: actor number, 1-based}. OStim sorts men to the front (OActorUtil.Sort), so the men take the lowest
    numbers; between people of the same sex the job's numbers decide (default: left to right in the preview).
    Returns (order of person ids or None, people still unmarked, problem text or None)."""
    unmarked = [p for p in people if sex.get(p["id"]) not in ("male", "female", "skip")]
    if unmarked:
        return None, unmarked, None
    cast = [p for p in people if sex.get(p["id"]) in ("male", "female")]
    if not cast:
        return None, [], "Mark at least one person M or F (everyone is left out)."
    if len(cast) > MAX_OSTIM_ACTORS:
        return None, [], (f"{len(cast)} people are marked; an OStim scene from video takes at most "
                          f"{MAX_OSTIM_ACTORS}. Leave some out (-).")
    actor = actor or {}
    nums = [actor.get(p["id"]) for p in cast]
    if all(n is not None for n in nums) and sorted(nums) == list(range(1, len(cast) + 1)):
        order = [p["id"] for p in sorted(cast, key=lambda p: actor[p["id"]])]
        if any(sex[a] == "female" and sex[b] == "male" for a, b in zip(order, order[1:])):
            return order, [], ("OStim puts men first: give the men the lowest actor numbers (actor 1 = a man "
                               "whenever there is one).")
        return order, [], None
    return [p["id"] for p in sorted(cast, key=lambda p: (sex[p["id"]] != "male", p["label"]))], [], None


def vanilla_path(out_mod, body, target_file):
    """The game's own path for an animation: male (and default) under animations/, female under animations/female/."""
    base = os.path.join(out_mod, "meshes", "actors", "character", "animations")
    return os.path.join(base, "female", target_file) if body == "female" else os.path.join(base, target_file)


def vanilla_paths(out_mod, body, target_file, catalog=None):
    """Every place a loose replacement for this body goes: the default one, plus the game's per-sex folder when the
    game has one (e.g. animations\\male\\mt_runforward.hkx), so it wins whichever the game loads."""
    out = [vanilla_path(out_mod, body, target_file)]
    if catalog is not None:
        stem = os.path.splitext(os.path.basename(target_file))[0]
        if body in catalog.files.get(stem.lower(), {}):
            out.append(os.path.join(out_mod, catalog.placement(stem, body)))
    return list(dict.fromkeys(os.path.normpath(x) for x in out))


def build_pack(j, log=print):
    """Pack builder tab (job output "builder"): finished AR27 scene packs -> one OStim pack named after the job's
    mod_name, in output_dir (tools/app/pack_builder.py). Returns the result for the window / CLI."""
    import pack_builder
    t0 = time.time()
    if not j.get("output_dir"):
        raise ValueError("Pick an output folder first.")
    res = pack_builder.build(j.get("builder") or pack_builder.new_plan(), j["output_dir"], j.get("mod_name") or "",
                             load_config()["hkxc"], log=log)
    res["builder"] = True
    res["seconds"] = round(time.time() - t0, 1)
    return res


def job_paths_b(j, camera=2):
    """Another camera's work folder (Camera angles tab): <work>_angle2 for camera 2, _angle3 for camera 3..."""
    return job_paths(j)[3] + f"_angle{int(camera)}"


def job_cameras(j):
    """The other cameras of a Camera angles job: [(camera number 2-5, video, match {id: A id | skip}, ignore set)].
    Camera 2 is video_b / match_b / person_ignore_b; cameras 3-5 come from more_views when more_cameras is on
    (rows with no video are skipped)."""
    out = []
    if j.get("video_b"):
        out.append((2, j["video_b"], {int(k): v for k, v in (j.get("match_b") or {}).items()},
                    {int(i) for i in j.get("person_ignore_b") or []}))
    if j.get("more_cameras"):
        for n, v in enumerate((j.get("more_views") or [])[:MAX_CAMERAS - 2], start=3):
            if (v or {}).get("video"):
                out.append((n, v["video"], {int(k): x for k, x in (v.get("match") or {}).items()},
                            {int(i) for i in v.get("ignore") or []}))
    return out


def camera_video(j, camera):
    """The video file of camera 2-5 in a job ('' if none)."""
    if camera == 2:
        return j.get("video_b") or ""
    views = j.get("more_views") or []
    return (views[camera - 3] or {}).get("video", "") if 0 <= camera - 3 < len(views) else ""


def neutral_name(video):
    """The default animation name: anim_<8 hex>, the same for the same video file (so a re-make overwrites it), but
    nothing of the video's name in it. Privacy: a video called "Smith family Christmas 2026.mp4" must not name a
    mod, a file or an OStim scene that people share (request, 2026-12-05)."""
    import hashlib
    return "anim_" + hashlib.sha256(os.path.abspath(video).lower().encode("utf-8")).hexdigest()[:8]


def job_paths(j):
    """Where a job writes: mod name, animation name, mod folder, work folder (tracking results, people.json, and the
    personal files: job.json, the log, the preview video). Names you type are used as they are; blank ones are
    neutral (neutral_name), never the video's file name."""
    src = j.get("source_anim") if j.get("output") == "edit" else j.get("video")
    anim = safe_name(j.get("anim_name") or neutral_name(src or ""))
    mod = j.get("mod_name") or f"AR27 - {anim}"
    return mod, anim, os.path.join(j["output_dir"], mod), os.path.join(j["output_dir"], "_vid2hkx_work", anim)


PRIVATE_FILES = ("job.json", "vid2hkx_log.txt")          # + any *preview.mp4: never in a mod folder


def keep_private(out_mod, work):
    """Move personal files an older AR27 left in the mod folder (job.json, the log, preview videos) into the work
    folder, so they can't be installed or shared with the mod. Returns the names moved."""
    moved = []
    if not os.path.isdir(out_mod):
        return moved
    os.makedirs(work, exist_ok=True)
    for f in os.listdir(out_mod):
        if f in PRIVATE_FILES or f.lower().endswith("preview.mp4"):
            dst = os.path.join(work, f)
            if os.path.exists(dst):
                base, ext = os.path.splitext(f)
                dst = os.path.join(work, f"{base}_old{ext}")
            shutil.move(os.path.join(out_mod, f), dst)
            moved.append(f)
    return moved


MAX_TRACK_FPS = 60      # faster videos are tracked at 60 fps (request, 2026-12-07: "what happens if a 120 fps video is
                        # input?"): the game file is 30 fps anyway; 120 fps took 4x the tracking time for nothing
LOW_FPS = 20            # below this, fast moves (swings, punches) happen between frames: say so
REPEAT_DIFF = 0.12      # a frame that differs from the previous one by less (mean grey level, 160 px wide) only
                        # repeats it: real frames of every test clip differ by >= 0.17, repeats by 0.01-0.1
REPEAT_SHARE = 0.10     # ...acted on only when at least this share of the clip repeats (a video saved with repeated
                        # frames, e.g. 16 fps as 24), never for a few still moments


def repeated_frames(clip):
    """Frames of the clip that only repeat the frame before (some video generators make 16 fps and save it as 24 by
    showing frames twice; the motion then steps). [] when it isn't such a video."""
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(clip)
        prev, d = None, []
        while True:
            ok, f = cap.read()
            if not ok:
                break
            g = cv2.cvtColor(cv2.resize(f, (160, max(1, int(160 * f.shape[0] / f.shape[1])))),
                             cv2.COLOR_BGR2GRAY).astype(np.float32)
            if prev is not None:
                d.append(float(np.abs(g - prev).mean()))
            prev = g
        cap.release()
        rep = [i + 1 for i, v in enumerate(d) if v < REPEAT_DIFF]
        return rep if len(rep) >= REPEAT_SHARE * (len(d) + 1) else []
    except Exception:  # noqa: BLE001
        return []


def video_fps(path):
    """The video's frame rate (0 if it can't be read)."""
    try:
        import cv2
        cap = cv2.VideoCapture(path)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        cap.release()
        return fps if 0 < fps < 1000 else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def source_key(j, video=None):
    """What the tracking depends on (video file + trim). Same key as last time in this output = reuse the tracking."""
    video = video or j["video"]
    key = {"video": os.path.abspath(video), "mtime": os.path.getmtime(video),
           "trim": [j.get("trim_start", 0.0), j.get("trim_end", 0.0)]}
    if video_fps(video) > MAX_TRACK_FPS + 0.5:     # only then: earlier tracking of normal videos stays reusable
        key["fps_cap"] = MAX_TRACK_FPS
    return key


def tracked_people(j, second=False, camera=None):
    """people.json from an earlier run of this video (second=True or camera=2: video B; camera=3-5: that camera)
    + trim into this output folder, or None if not tracked yet."""
    try:
        camera = camera or (2 if second else None)
        work = job_paths_b(j, camera) if camera else job_paths(j)[3]
        with open(os.path.join(work, "source.json"), encoding="utf-8") as f:
            if json.load(f) != source_key(j, camera_video(j, camera) if camera else None):
                return None
        with open(os.path.join(work, "people.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_people(body_pkl, clip, out_json, out_png):
    """people.json (who is in the clip, with a box per frame, for the GUI's picker) + a labelled preview image.
    Returns the main people (in at least 15% of the clip), numbered 1.. in the order they first appear."""
    import pickle
    import retarget as rt
    with open(body_pkl, "rb") as f:
        r = pickle.load(f)
    everyone = rt.people_in(r["frames"], fps=float(r.get("fps") or rt.REF_FPS))
    main = [p for p in everyone if p["main"]]
    for i, p in enumerate(main):
        p["label"] = i + 1
    T = len(r["frames"])
    data = {"frames": T, "fps": float(r["fps"]), "size": [int(v) for v in r["size"]], "clip": clip,
            "people": [{k: (p[k] if k != "boxes" else {str(t): [round(v, 1) for v in b] for t, b in p[k].items()})
                        for k in ("id", "label", "tracks", "frames", "coverage", "first", "last", "boxes", "hidden",
                                  "hidden_at", "visible") if k in p}
                       for p in main]}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f)
    # preview: the frame where the most main people are visible (middle of the clip on ties)
    try:
        import cv2
        def overlap(t):     # total box overlap at frame t: prefer frames where the people stand apart
            bs = [p["boxes"][str(t)] for p in data["people"] if str(t) in p["boxes"]]
            return sum(max(0.0, min(u[2], v[2]) - max(u[0], v[0])) * max(0.0, min(u[3], v[3]) - max(u[1], v[1]))
                       for i, u in enumerate(bs) for v in bs[i + 1:])
        best = max(range(T), key=lambda t: (sum(str(t) in p["boxes"] for p in data["people"]), -overlap(t),
                                            -abs(t - T // 2)))
        cap = cv2.VideoCapture(clip)
        cap.set(cv2.CAP_PROP_POS_FRAMES, best)
        ok, img = cap.read()
        cap.release()
        if ok:
            for p in data["people"]:
                b = p["boxes"].get(str(best))
                if b:
                    x0, y0, x1, y1 = (int(v) for v in b)
                    cv2.rectangle(img, (x0, y0), (x1, y1), (240, 200, 60), 3)
                    cv2.putText(img, str(p["label"]), (x0 + 8, y0 + 44), cv2.FONT_HERSHEY_SIMPLEX, 1.6,
                                (240, 200, 60), 4)
            cv2.imwrite(out_png, img)
    except Exception:  # noqa: BLE001  (the image is a convenience; people.json is what matters)
        pass
    fps = max(1.0, float(r["fps"]))
    return [dict(id=p["id"], label=p["label"], coverage=p["coverage"], note=rt.hidden_note(p, fps))
            for p in data["people"]]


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
                               "(or allow it in your antivirus) and press the Make button again.") from e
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
        edit = j.get("output") == "edit"
        if edit and j.get("edit_actors"):            # Import .glb... with characters: every file must be there
            for act in j["edit_actors"]:
                for f in act.get("files") or []:
                    if not os.path.exists(f.get("path", "")):
                        raise ValueError(f"{f.get('path')} isn't there any more: import it again.")
            if not j.get("source_anim"):             # names the work folder and the animation
                j = self.job = dict(j, source_anim=j["edit_actors"][0]["files"][0]["path"])
        elif edit:
            if not j.get("source_anim") or not os.path.exists(j["source_anim"]):
                raise ValueError("Pick the animation file to edit first.")
        elif not j.get("video") or not os.path.exists(j["video"]):
            raise ValueError("Pick a video file first.")
        if not j.get("output_dir"):
            raise ValueError("Pick an output folder first.")
        missing = [] if edit else missing_signups(self.cfg, fingers=j.get("fingers", True))
        if missing:
            raise ValueError(signups_text(missing))
        mod, anim, out_mod, work = job_paths(j)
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
        # the mod folder gets only what the game needs: job.json (the video's path, your user name), the log (paths,
        # this PC) and the preview video (the source video's own frames) stay in the work folder (request, 2026-12-05)
        self._logfile = open(os.path.join(work, "vid2hkx_log.txt"), "a", encoding="utf-8")
        t0 = time.time()
        import sysmon
        mon = sysmon.Monitor(every=1.0)          # peak GPU memory / RAM for the log (what this PC needed)
        try:
            self.log(f"=== vid2hkx job '{anim}' -> {out_mod}")
            g, r = sysmon.gpu(), sysmon.ram()
            self.log("this PC: " + ", ".join(x for x in (
                f"{g[0]} ({g[2]:.0f} GB)" if g else "GPU not readable (nvidia-smi)",
                f"RAM {r[1]:.0f} GB" if r else "") if x))
            moved = keep_private(out_mod, work)
            if moved:
                self.log("privacy: moved " + ", ".join(moved) + " (made by an older AR27) out of the mod folder into "
                         "the work folder")
            with open(os.path.join(work, "job.json"), "w", encoding="utf-8") as f:
                json.dump(j, f, indent=2)
            # retarget runs in this process: it needs FAB_HOME (SMPL) and the FAB repo (SMPL loader)
            os.environ["FAB_HOME"] = os.path.join(self.cfg["toolchain_root"], "cache", "fab")
            os.environ["FAB_REPO"] = os.path.join(self.cfg["toolchain_root"], "FAB")
            import retarget as rt
            rt.FAB_REPO = os.environ["FAB_REPO"]
            if edit:
                return self._edit(j, rt, out_mod, work, mod, anim, t0)
            # 1 prepare + 2 body (tracking is reused when the same video + trim was tracked here before)
            clip, body_pkl, reuse = self._track(j, j["video"], work)
            # who is in the clip? (one person: carry on; several: the job must say which one)
            people_json, people_png = os.path.join(work, "people.json"), os.path.join(work, "people.png")
            people = write_people(body_pkl, clip, people_json, people_png)
            ignore = {int(i) for i in j.get("person_ignore") or []}
            if ignore:
                left_out = [p["label"] for p in people if p["id"] in ignore]
                people = [p for p in people if p["id"] not in ignore]
                if left_out:
                    self.log("unticked (left out): person " + ", ".join(str(n) for n in left_out))
                if not people:
                    raise ValueError("Every person is unticked. Tick the people to convert in the panel on the "
                                     "right.")
            for p in people:
                if p["note"]:
                    self.log(f"WARNING: person {p['label']} is {p['note']}. They can't be converted (too much of "
                             f"their motion would be guessed): mark them - (left out), or use a clip or camera "
                             f"angle where they stay in view.")
            person = j.get("person")
            ostim = j.get("output") == "ostim"
            if not ostim and person is None and len(people) == 1 and ignore:
                person = j["person"] = people[0]["id"]           # the only one left ticked
            if ostim:
                order, sexes = self._ostim_cast(j, people, people_json, people_png)
                if job_cameras(j):
                    body_pkl = self._second_angle(j, work, people, order)
            elif person is None and len(people) > 1:
                err = NeedPerson(people, people_json, people_png)
                self.log(str(err))
                raise err
            if person is not None and not ostim:
                with open(people_json, encoding="utf-8") as f:
                    known = {t: p for p in json.load(f)["people"] for t in p["tracks"]}
                if int(person) not in known:
                    raise ValueError(f"Person {person} isn't in this video's tracking (found: "
                                     + ", ".join(f"person {p['id']}" for p in people) + "). Pick again.")
                self.log(f"person: {known[int(person)]['label']} of {len(people)} (track {person}, "
                         f"{known[int(person)]['coverage']:.0%} of the clip)")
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
            if ostim:
                return self._finish_ostim(j, rt, body_pkl, hands_pkl, clip, out_mod, work, mod, anim, order, sexes, t0)
            # 4 retarget + 5 checks
            self._step(3)
            built, pre = {}, []          # pre: each body's animation before the Studio (for the 3D preview)
            import skeletons
            beast = skeletons.is_beast(j)
            skel_xml = self._skeleton_xml(j)
            if beast:
                self.log(f"skeleton: {skeletons.PROFILES[skeletons.profile(j)]['label']} ({os.path.basename(skel_xml)})"
                         f", animations in {skeletons.anim_dir(j)}")
            bodies = ["beast"] if beast else (j.get("bodies") or ["male"])
            ch_from, ch_into = self._chain_poses(j, skel_xml, work)
            reports = []
            for bi, body in enumerate(bodies):
                self._step(3, bi / max(1, len(bodies)))
                tw = (j.get("tweaks") or {}).get("male" if body == "beast" else body) or {}
                names, parents, out_t, out_q, info = rt.retarget(       # loop blend after the Studio (below)
                    body_pkl, skel_xml, j.get("fps", 30.0), 0.0,
                    foot_lock=j.get("foot_lock", True), airborne=j.get("airborne", True),
                    hand_ik=j.get("hand_contact", True), hands_pkl=hands_pkl,
                    hand_orient=j.get("hand_orient", True), body="male" if body == "beast" else body, tweaks=tw,
                    person=j.get("person"),
                    posture="creature" if beast and (j.get("skeleton") or {}).get("creature_video") else "performer",
                    level=j.get("level", "auto"))
                import adjust
                m = j.get("match") or {}
                matched = bool(m.get("on") and j.get("target_file"))
                uncut = (out_t.copy(), list(out_q))           # the 3D view applies Cut / Hold live (not after Match)
                if adjust.length_on(j):
                    out_t, out_q, _a = adjust.apply_length(rt, names, parents, out_t, out_q, j.get("fps", 30.0), j,
                                                           rest=rt.load_skeleton_rest(skel_xml)[2:],
                                                           log=self.log if bi == 0 else None)
                notes, lb_max = [], None
                if m.get("on") and j.get("target_file"):
                    out_t, out_q, notes, lb_max = self._match(j, rt, names, parents, out_t, out_q, body, work)
                pv_t, pv_q = (out_t, out_q) if matched else uncut
                pre.append((pv_t.copy(), list(pv_q), body,
                            tw.get("ua_cancel") if tw.get("ua_cancel") is not None else 0.5))
                n_out, p_out, out_t, out_q = self._studio(j, rt, names, parents, out_t, out_q, 0, tw,
                                                          skeleton=skel_xml)
                lb = adjust.loop_frames(j, j.get("fps", 30.0))
                if lb > 0 and j.get("back_to_start") and bi == 0:
                    self.log(adjust.loop_off_note(j))
                if not lb and j.get("loop_blend") and bi == 0:
                    self.log(adjust.loop_off_note(j))
                if lb_max is not None:
                    lb = min(lb, lb_max)
                if lb > 0:                                   # as in OStim scenes: adjustments first, then the loop
                    out_q, out_t = rt.blend_to_start(out_q, out_t, lb)
                if ch_from or ch_into:                       # chained: starts / ends exactly on the other clips
                    acts1 = [(out_t, out_q)]
                    adjust.apply_chain(rt, n_out, p_out, acts1, j.get("fps", 30.0), j, ch_from[:1], ch_into[:1],
                                       log=self.log if bi == 0 else None)
                    out_t, out_q = acts1[0]
                reports.append((body, n_out, p_out, out_t, out_q))
                xml = os.path.join(work, f"{anim}_{body}.xml")
                rt.write_anim(xml, out_t, out_q, j.get("fps", 30.0), annotations=notes)
                chk = rt.check(n_out, p_out, out_t, out_q, j.get("fps", 30.0))
                self._step(4)
                fps_o = j.get("fps", 30.0)
                msg = (f"{body}: {len(out_t)} frames, {(len(out_t) - 1) / fps_o:.2f} s | max step "
                       f"{chk['max_step_deg']:.1f} deg/frame ({chk['max_step_bone']}) | {info.get('body', '')}")
                self.log(msg)
                if info.get("level"):
                    self.log(f"{body}: level from {info['level']}")
                if chk["max_step_deg"] > j.get("max_step_block", 45.0):
                    raise RuntimeError(f"{body}: a bone jumps {chk['max_step_deg']:.0f} deg in one frame "
                                       f"({chk['max_step_bone']}). That's a flip; not exporting. Try trimming the "
                                       f"clip around the problem, or turn off FAH hand orientation.")
                if chk["max_step_deg"] > j.get("max_step_warn", 25.0):
                    self.log(f"   WARNING: fast motion ({chk['max_step_deg']:.0f} deg/frame). Fine for spins; "
                             f"check the preview.")
                built[body] = (xml, info, chk)
                if j.get("preview", True) and bi == 0:
                    pv = os.path.join(work, f"{anim}_preview.mp4")
                    rt.preview(pv, n_out, p_out, out_t, out_q, j.get("fps", 30.0), clip)
                    self.log(f"preview: {pv}")
            self._save_preview(work, names, parents, j.get("fps", 30.0), pre, "bodies", skel_xml,
                               skeletons.profile(j), uncut=not matched)
            self._pose_file(j, rt, work, anim, reports, j.get("fps", 30.0))
            # 6 convert + 7 package
            self._step(5)
            if j.get("output") == "animation":
                return self._finish_plain(j, built, out_mod, work, mod, anim, t0)
            return self._finish_oar(j, built, out_mod, work, mod, anim, t0)
        except Cancelled:
            self.log("=== CANCELLED")
            raise
        except NeedChoice:
            self.log("=== WAITING: make the choice above, then process again")
            raise
        except Exception as e:
            self.log(f"=== FAILED: {e}")
            raise
        finally:
            mon.stop()
            if mon.peak_line():
                self.log(mon.peak_line())
            self._logfile.close()
            self._logfile = None

    def _game_res(self, quiet=False):
        """The user's game files (gameres.GameResources) from the Game folders settings, or None."""
        if getattr(self, "_res", None) is None:
            import gameres
            prefs = gameres.load_prefs(CONFIG_PATH)
            if not prefs.get("game_data"):
                if quiet:
                    return None
                raise ValueError("This needs your game folders: Studio tab -> 3D preview -> Game folders...")
            self._res = gameres.GameResources(prefs["game_data"], prefs.get("mo2_mods", ""),
                                              prefs.get("mo2_profile", ""))
        return self._res

    def _blender_export(self, j, out_mod, files, work):
        """"Also export for Blender": <mod>/_for_blender/<name>.glb (Blender opens it with File > Import > glTF 2.0,
        no add-on) + the older 32-bit LE copies for the blender-hkx add-on (tools/blender), + the how-to."""
        import animfile
        import gltfanim
        import retarget as rt
        dst = os.path.join(out_mod, "_for_blender")
        os.makedirs(dst, exist_ok=True)
        skel = self._skeleton_xml(j)
        _n, _p, rest_t, rest_q = rt.load_skeleton_rest(skel)
        for f in files:
            name = os.path.splitext(os.path.basename(f))[0]
            a = animfile.read(f, skel, self.cfg["hkxc"], os.path.join(work, "blender"))
            if len(a["names"]) != len(rest_q):         # an All bones (116) file: its own rest pose
                _n, _p, rest_t, rest_q = rt.load_skeleton_rest(skel, full=True)
            out = gltfanim.write_glb(os.path.join(dst, name + ".glb"), a["names"], a["parents"], a["t"], a["q"],
                                     a["fps"], rest_t, rest_q, a["annotations"], name)
            self.log(f"Blender: {os.path.basename(out)} (File > Import > glTF 2.0; set Frame Rate to "
                     f"{a['fps']:.0f} first)")
        self._run([sys.executable, "-I", os.path.join(TOOLS, "blender", "export_for_blender.py"), dst] + files,
                  self._env(), "Blender export (LE)")

    def _skeleton_xml(self, j):
        import skeletons
        if not skeletons.is_beast(j):
            return self.cfg["skeleton_xml"]
        res = None if skeletons.profile(j) == "custom" else self._game_res()
        return skeletons.skeleton_xml(j, self.cfg, res)

    def _loose_paths(self, j, out_mod, body):
        """Loose (vanilla-path) copies: beasts into their own animations folder; humans per vanilla_paths."""
        import skeletons
        if body == "beast":
            return [os.path.join(out_mod, skeletons.anim_dir(j), j["target_file"])]
        return vanilla_paths(out_mod, body, j["target_file"], self._game_catalog(j, quiet=True))

    def _game_catalog(self, j, quiet=False):
        """The user's game animations (gameanims.Catalog) from the 3D preview's Game folders, or None."""
        if getattr(self, "_catalog", None) is None:
            import gameanims
            import gameres
            prefs = gameres.load_prefs(CONFIG_PATH)
            if not prefs.get("game_data"):
                if quiet:
                    return None
                raise ValueError("Match a game animation needs your game folders: Studio tab -> 3D preview -> Game "
                                 "folders... (or the Game folders button next to Match).")
            res = gameres.GameResources(prefs["game_data"], prefs.get("mo2_mods", ""), prefs.get("mo2_profile", ""))
            import skeletons
            self._catalog = gameanims.Catalog(res, self.cfg["hkxc"], anim_dir=skeletons.anim_dir(j))
        return self._catalog

    def _match(self, j, rt, names, parents, out_t, out_q, body, work):
        """Fit this body's animation to the game's own version of the target (gameanims.fit). Returns
        (out_t, out_q, the game's footstep events, the longest loop blend in frames or 0 for one-shots)."""
        import gameanims
        cat = self._game_catalog(j)
        stem = os.path.splitext(os.path.basename(j["target_file"]))[0]
        info = cat.info(stem, "" if body == "beast" else body, os.path.join(work, "_game"))
        if info is None:
            raise ValueError(f"'{j['target_file']}' isn't one of your game's character animations. Pick one from the "
                             "list (Match a game animation).")
        m = dict(j.get("match") or {})
        if m.get("hit_game") not in (None, ""):
            info["hit"] = float(m["hit_game"])
        ev = ", ".join(f"{n} {t:.2f} s" for t, n in info["events"][:6]) or "none found under this name"
        self.log(f"match {body}: the game's {stem} ({info['source']}): {info['duration']:.3f} s, "
                 f"{'loops' if info['loop'] else 'plays once'}; footstep events: "
                 f"{', '.join(f'{x} {t:.2f}' for t, x in info['annotations']) or 'none'}; gameplay events: {ev}")
        if info["hit"] is None and m.get("hit") not in (None, ""):
            self.log("   WARNING: no HitFrame known for this animation, so the impact can't be lined up. Type the "
                     "game's hit time (Hit in game) if you know it.")
        out_t, out_q, lines = gameanims.fit(names, parents, out_t, out_q, j.get("fps", 30.0), m, info)
        for ln in lines:
            self.log(f"match {body}: {ln}")
        fps = j.get("fps", 30.0)
        lb_max = int(round(0.25 * info["duration"] * fps)) if info["loop"] else 0
        return out_t, out_q, info["annotations"], lb_max

    def _save_preview(self, work, names, parents, fps, pre, kind, skeleton=None, profile="human", uncut=False):
        """<work>/preview.npz: the animation before the user's adjustments, for the Studio's 3D preview."""
        try:
            import preview3d
            preview3d.save_preview(os.path.join(work, "preview.npz"), names, parents, fps,
                                   [(t, q) for t, q, _, _ in pre], [s for _, _, s, _ in pre],
                                   [u for _, _, _, u in pre], kind, skeleton=skeleton or self.cfg["skeleton_xml"],
                                   profile=profile, uncut=uncut)
        except Exception as e:  # noqa: BLE001  (the preview is a convenience; never fail the job for it)
            self.log(f"3D preview data not saved: {e}")

    def _chain_poses(self, j, skel_xml, work):
        """Chaining (adjust.apply_chain): the last poses of the chain_from files and the first poses of the
        chain_into files, one per actor. ([] , []) when not chained."""
        import adjust
        import animfile
        out = []
        for which, last in (("from", True), ("into", False)):
            ps = []
            for p in adjust.chain_files(j, which):
                if not os.path.exists(p):
                    raise ValueError(f"Chain: {p} isn't there any more. Pick it again, or Clear the chain.")
                ps.append(animfile.pose_of(p, skel_xml, self.cfg["hkxc"], os.path.join(work, "chain"), last=last))
            out.append(ps)
        return out

    def _pose_file(self, j, rt, work, anim, items, fps):
        """<work>/<anim>_poses.txt: every bone's exact position and turn at the first and last frame (scene
        coordinates), for lining the next animation up (request, 2026-12-05). items: [(label, names, parents, t, q)]."""
        import adjust
        try:
            path = os.path.join(work, f"{anim}_poses.txt")
            txt = []
            for lab, names, parents, t, q in items:
                txt.append(adjust.pose_report(rt, names, parents, [(t, q)], fps, [lab], title=anim))
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n\n".join(txt) + "\n")
            self.log(f"pose report (every bone's exact position, first and last frame): {path}")
        except Exception as e:  # noqa: BLE001  (a convenience: never fail the job for it)
            self.log(f"pose report not written: {e}")

    def _studio(self, j, rt, names, parents, out_t, out_q, actor, tw, skeleton=None):
        """The Studio's per-bone offsets for actor 1 or 2 (index 0 / 1), if the Studio is ticked. skeleton: the one
        animated (a beast's), default the human one: the Studio's axes and planted feet use its rest pose."""
        import adjust
        if not (j.get("studio") or {}).get("on"):
            return names, parents, out_t, out_q
        skeleton = skeleton or self.cfg["skeleton_xml"]
        if getattr(self, "_rest_for", None) != skeleton:        # a werewolf used the human rest pose until 2026-12-04
            self._rest, self._rest_for = rt.load_skeleton_rest(skeleton), skeleton
        if adjust.uses_full(rt, j) and len(names) < rt.N_TRACKS_FULL:     # All bones: wings, belly, items
            n0 = len(names)
            names, parents, out_t, out_q = rt.extend_to_full(names, parents, out_t, out_q, skeleton)
            if len(names) > n0 and actor == 0:
                self.log(f"all bones: the animation drives {len(names)} bones (wings / belly / items posed)")
        _, _, rest_t, rest_q = rt.load_skeleton_rest(skeleton, full=len(names) > rt.N_TRACKS) \
            if len(names) > rt.N_TRACKS else self._rest
        ua = tw.get("ua_cancel") if tw.get("ua_cancel") is not None else 0.5
        adjust.apply_studio(rt, names, parents, out_t, out_q, rest_t, rest_q, j, actor, ua, j.get("fps", 30.0),
                            log=self.log)
        return names, parents, out_t, out_q

    def _track(self, j, video, work, label=""):
        """1 prepare (copy/trim into the work folder) + 2 body (FAB). Reuses the tracking when this work folder
        already tracked the same video + trim. Returns (clip, body_pkl, reused)."""
        src = source_key(j, video)
        src_file = os.path.join(work, "source.json")
        reuse = False
        if j.get("reuse_tracking", True) and os.path.exists(src_file):
            with open(src_file, encoding="utf-8") as f:
                reuse = json.load(f) == src
        self._step(0)
        clip = os.path.join(work, "clip.mp4")
        if reuse and os.path.exists(clip):
            self.log(f"prepare{label}: same video and trim as last time; reusing the tracking results")
        else:
            for stale in ("clip.mp4", "body.pkl", "hands.pkl", "source.json", "people.json", "people.png",
                          "body_whole_frame.pkl", "boxes_whole.npz", "boxes_body.npz"):
                if os.path.exists(os.path.join(work, stale)):
                    os.remove(os.path.join(work, stale))
            reuse = False
        args = [os.path.join(self.cfg["ffmpeg_bin"], "ffmpeg.exe"), "-y", "-loglevel", "error"]
        if j.get("trim_start", 0) > 0:
            args += ["-ss", f"{j['trim_start']:.3f}"]
        args += ["-i", video]
        if j.get("trim_end", 0) > 0:
            args += ["-t", f"{max(0.1, j['trim_end'] - j.get('trim_start', 0)):.3f}"]
        vfps = video_fps(video)
        if src.get("fps_cap"):
            args += ["-vf", f"fps={src['fps_cap']}"]
        args += ["-an", "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "libx264", "-crf", "16",
                 "-pix_fmt", "yuv420p", clip]
        if not reuse:
            if src.get("fps_cap"):
                self.log(f"prepare{label}: the video is {vfps:.0f} fps: tracked at {src['fps_cap']} fps (the game "
                         f"file is 30 fps; more frames only take longer)")
            elif 0 < vfps < LOW_FPS:
                self.log(f"   NOTE: the video is only {vfps:.0f} fps: fast moves (swings, punches) can happen "
                         f"between frames and come out softened. 24 fps or more is better for fast action.")
            self._run(args, self._env(), f"prepare{label}")
            with open(src_file, "w", encoding="utf-8") as f:
                json.dump(src, f)
        rep_file = os.path.join(work, "repeats.json")
        if not reuse or not os.path.exists(rep_file):
            rep = repeated_frames(clip)
            with open(rep_file, "w", encoding="utf-8") as f:
                json.dump({"repeats": rep}, f)
            if rep:
                self.log(f"prepare{label}: the video repeats {len(rep)} of its frames (made at a lower frame rate and "
                         f"saved at a higher one?): they're filled in from the real frames, so the motion flows")
        self._step(1)
        body_pkl = os.path.join(work, "body.pkl")
        fab = os.path.join(self.cfg["fab_venv"], "Scripts", "fab-video.exe")
        if reuse and os.path.exists(body_pkl):
            self.log(f"FAB (body){label}: reused")
        else:
            self._run([fab, clip, "--no-render", "--results", body_pkl, "--eager", "--tracker", "oc"],
                      self._env(), f"FAB (body){label}")
        self._nobody_found(fab, clip, body_pkl, work, label)
        return clip, body_pkl, reuse

    def _nobody_found(self, fab, clip, body_pkl, work, label=""):
        """FAB's person detector found nobody in the whole clip: a creature it doesn't take for a person (a black,
        shaggy AI werewolf scored under 0.01; request, 2026-12-04). FAB itself fits such bodies well when it is handed
        a box, so: one pass with the whole frame as the box, then a second with a box per frame around the first
        pass's keypoints (padded, smoothed). Clips where anyone was detected are left alone."""
        import pickle
        import numpy as np
        with open(body_pkl, "rb") as f:
            r = pickle.load(f)
        frames = r["frames"]
        # also when the detector found the one body only now and then (a dark AI werewolf: 74 of 145 frames, on and
        # off; request, 2026-12-04): the frames it found give the boxes, the gaps are filled in between. Only clips
        # that never show two people at once and have frames with nobody: those failed before ("nobody tracked").
        if not frames or max(len(fr["people"]) for fr in frames) > 1 or all(fr["people"] for fr in frames):
            return
        W, H = r["size"]
        T = len(frames)
        seen = [t for t, fr in enumerate(frames) if fr["people"]]
        whole, boxes = os.path.join(work, "boxes_whole.npz"), os.path.join(work, "boxes_body.npz")
        pass1 = os.path.join(work, "body_whole_frame.pkl")
        if seen:
            self.log(f"FAB (body){label}: the person detector found the body in only {len(seen)} of {T} frames (a "
                     f"creature it doesn't always take for a person?); filling the gaps from those frames, then a "
                     f"box around the body")
            got = np.array([np.asarray(frames[t]["people"][0]["box"], float)[:4] for t in seen])
            b1 = np.stack([np.interp(np.arange(T), seen, got[:, c]) for c in range(4)], 1)
            c, half = (b1[:, :2] + b1[:, 2:]) / 2, (b1[:, 2:] - b1[:, :2]) * 0.6     # 20% bigger: the gaps guess
            b1 = np.concatenate([c - half, c + half], 1)
            b1[:, [0, 2]] = b1[:, [0, 2]].clip(0, W)
            b1[:, [1, 3]] = b1[:, [1, 3]].clip(0, H)
        else:
            self.log(f"FAB (body){label}: the person detector found nobody in this clip (a creature it doesn't take "
                     f"for a person?); tracking the whole frame instead, then a box around the body")
            b1 = np.tile(np.array([[0.0, 0.0, W, H]]), (T, 1))
        np.savez(whole, box=b1)
        self._run([fab, clip, "--no-render", "--results", pass1, "--eager", "--boxes", whole],
                  self._env(), f"FAB (body, first pass){label}")
        with open(pass1, "rb") as f:
            r1 = pickle.load(f)
        bx = []
        for fr in r1["frames"]:
            k = np.asarray(fr["people"][0]["keypoints2d"], float)[:, :2] if fr["people"] else np.zeros((0, 2))
            k = k[np.isfinite(k).all(1)]
            if len(k) < 2:
                bx.append([0.0, 0.0, W, H])
                continue
            (x0, y0), (x1, y1) = k.min(0), k.max(0)
            cx, cy, s = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) * 1.3 / 2
            bx.append([cx - s, cy - s, cx + s, cy + s])
        bx = np.array(bx)
        ker = np.ones(5) / 5                                     # a 5-frame moving average (edges: repeat the end)
        bx = np.stack([np.convolve(np.pad(bx[:, c], 2, mode="edge"), ker, "valid") for c in range(4)], 1)
        bx[:, [0, 2]] = bx[:, [0, 2]].clip(0, W)
        bx[:, [1, 3]] = bx[:, [1, 3]].clip(0, H)
        np.savez(boxes, box=bx)
        self._run([fab, clip, "--no-render", "--results", body_pkl, "--eager", "--boxes", boxes],
                  self._env(), f"FAB (body, box around the body){label}")

    def _second_angle(self, j, work, people_a, order):
        """Camera angles: track every other camera's video, match its people to the scene's (camera 1) people, and
        merge all the trackings (tools/fuse_views.py). Returns the merged body.pkl, in camera 1's camera and
        format. Two cameras write body_two_angles.pkl (as before); more write body_<n>_angles.pkl."""
        cams = job_cameras(j)
        la = {p["id"]: p["label"] for p in people_a}
        views, used = [], set()
        for cam, video, match, ignore in cams:
            name = "the second video" if cam == 2 else f"camera {cam}'s video"
            if not os.path.exists(video):
                raise ValueError(f"{name[0].upper() + name[1:]} can't be found. Pick it again in the Camera angles "
                                 f"tab.")
            work_b = job_paths_b(j, cam)
            os.makedirs(work_b, exist_ok=True)
            clip_b, body_b, _ = self._track(j, video, work_b, " (second angle)" if cam == 2 else f" (camera {cam})")
            json_b, png_b = os.path.join(work_b, "people.json"), os.path.join(work_b, "people.png")
            people_b = [p for p in write_people(body_b, clip_b, json_b, png_b) if p["id"] not in ignore]
            if not people_b:
                raise ValueError(f"Nobody is ticked in {name}.")
            if len(people_b) == 1 and len(order) == 1 and not match:
                match = {people_b[0]["id"]: str(order[0])}      # one person in each: nothing to ask
            pairs, missing, problem = match_b(people_a, order, people_b, match)
            if missing:
                err = NeedMatch(people_b, json_b, png_b, missing, camera=cam)
                self.log(str(err))
                raise err
            if problem:
                raise ValueError(f"Camera {cam}: {problem}")
            lb = {p["id"]: p["label"] for p in people_b}
            self.log(f"camera {cam}: " + ", ".join(f"first-video person {la[a]} = its person {lb[b]}"
                                                   for a, b in pairs.items()))
            views.append((body_b, pairs, lb))
            used.update(pairs)
        unpaired = [la[a] for a in order if a not in used]
        if unpaired:
            self.log("camera angles: person " + ", ".join(map(str, unpaired)) + " is only in the first video "
                     "(used as is)")
        import fuse_views
        n = len(views) + 1
        fused = os.path.join(work, "body_two_angles.pkl" if n == 2 else f"body_{n}_angles.pkl")
        self.log(f"camera angles: merging {n} cameras")
        fuse_views.fuse_many(os.path.join(work, "body.pkl"), views, fused, log=self.log, labels_a=la)
        return fused

    # ---------- OStim couple scene ----------
    def _ostim_cast(self, j, people, people_json, people_png):
        """Who plays which OStim actor (see ostim_cast): 1-5 people marked M/F, the rest left out."""
        sex = {int(k): v for k, v in (j.get("person_sex") or {}).items()}
        actor = {int(k): int(v) for k, v in (j.get("person_actor") or {}).items()}
        order, missing, problem = ostim_cast(people, sex, actor)
        if missing:
            err = NeedSex(people, people_json, people_png, missing)
            self.log(str(err))
            raise err
        if problem:
            raise ValueError(problem)
        label = {p["id"]: p["label"] for p in people}
        note = {p["id"]: p.get("note") for p in people}
        bad = [f"person {label[i]} is {note[i]}" for i in order if note[i]]
        if bad and not job_cameras(j):    # stop before hand tracking (another camera may fill them in)
            raise ValueError("; ".join(bad) + ". The converter needs to see each person in at least "
                             f"{__import__('retarget').MIN_VISIBLE:.0%} of the clip, or it would have to invent their moves. Use a "
                             "clip (or a camera angle) where everyone stays in view, or mark them - (left out).")
        self.log("OStim cast: " + ", ".join(f"actor {a + 1} = person {label[i]} ({sex[i]})"
                                            for a, i in enumerate(order)))
        if len(order) > 2:
            self.log(f"NOTE: {len(order)} people. Beyond two, the trackers lose track of overlapping bodies more "
                     "often, so expect more deformation. Not advised; check the preview carefully.")
        return order, sex

    def _edit(self, j, rt, out_mod, work, mod, anim, t0):
        """Edit animation tab: an animation you already have (animfile.read) -> the Studio -> loop blend -> checks
        -> plain .hkx files or an OAR mod, exactly as a video's animation from the retarget step on. No tracking."""
        import animfile
        import skeletons
        if not j.get("edit_actors") and j.get("edit_as") == "ostim":     # one file as a one-actor OStim scene
            if skeletons.is_beast(j):
                raise ValueError("An OStim scene is for people: pick the Human skeleton (or save as .hkx files).")
            j = dict(j, edit_actors=[{"body": (j.get("bodies") or ["male"])[0],
                                      "files": [{"path": j["source_anim"], "anim": j.get("glb_animation") or ""}]}])
        if j.get("edit_actors"):
            return self._edit_actors(j, rt, out_mod, work, mod, anim, t0)
        self._step(3)
        skel_xml = self._skeleton_xml(j)
        a = animfile.read(j["source_anim"], skel_xml, self.cfg["hkxc"], work, anim_name=j.get("glb_animation") or None)
        names, parents, fps = a["names"], a["parents"], a["fps"]
        j = dict(j, fps=fps)                       # the file's own frame rate: Studio ranges, loop blend, export
        self.log(f"editing: {os.path.basename(j['source_anim'])}: {a['frames']} frames, {a['duration']:.2f} s "
                 f"({fps:.0f} fps), {a['tracks']} bone tracks, {len(a['annotations'])} events, skeleton "
                 f"{skeletons.PROFILES[skeletons.profile(j)]['label']}")
        if a["note"]:
            self.log(f"WARNING: {a['note']}")
        bodies = ["beast"] if skeletons.is_beast(j) else (j.get("bodies") or ["male"])
        built, pre = {}, []
        ch_from, ch_into = self._chain_poses(j, skel_xml, work)
        reports = []
        for bi, body in enumerate(bodies):
            self._step(3, bi / max(1, len(bodies)))
            out_t, out_q = a["t"].copy(), list(a["q"])
            notes = a["annotations"]
            pre.append((out_t.copy(), list(out_q), body, 0.5))      # uncut: the 3D view applies Cut / Hold live
            import adjust
            if adjust.length_on(j):
                out_t, out_q, notes = adjust.apply_length(rt, names, parents, out_t, out_q, fps, j,
                                                          rest=rt.load_skeleton_rest(skel_xml)[2:],
                                                          annotations=a["annotations"],
                                                          log=self.log if bi == 0 else None)
            n_out, p_out, out_t, out_q = self._studio(j, rt, names, parents, out_t, out_q, 0, {}, skeleton=skel_xml)
            lb = adjust.loop_frames(j, fps)
            if lb > 0 and j.get("back_to_start") and bi == 0:
                self.log(adjust.loop_off_note(j))
            if not lb and j.get("loop_blend") and bi == 0:
                self.log(adjust.loop_off_note(j))
            if lb > 0:
                out_q, out_t = rt.blend_to_start(out_q, out_t, lb)
            if ch_from or ch_into:
                acts1 = [(out_t, out_q)]
                adjust.apply_chain(rt, n_out, p_out, acts1, fps, j, ch_from[:1], ch_into[:1],
                                   log=self.log if bi == 0 else None)
                out_t, out_q = acts1[0]
            reports.append((body, n_out, p_out, out_t, out_q))
            if j.get("glb_export"):              # Export .glb: one file (what Save would make, as glTF)
                return self._edit_glb(j, rt, skel_xml, out_mod, work, anim, n_out, p_out, out_t, out_q, fps, notes, t0)
            xml = os.path.join(work, f"{anim}_{body}.xml")
            rt.write_anim(xml, out_t, out_q, fps, annotations=notes)
            chk = rt.check(n_out, p_out, out_t, out_q, fps)
            self._step(4)
            self.log(f"{body}: {len(out_t)} frames, {(len(out_t) - 1) / fps:.2f} s | max step "
                     f"{chk['max_step_deg']:.1f} deg/frame ({chk['max_step_bone']})")
            if chk["max_step_deg"] > j.get("max_step_warn", 25.0):   # the user's own animation: warn, never block
                self.log(f"   WARNING: fast motion ({chk['max_step_deg']:.0f} deg/frame on {chk['max_step_bone']}). "
                         "Fine for spins and the original's own fast moves; check it in the 3D preview.")
            built[body] = (xml, {}, chk)
        self._save_preview(work, names, parents, fps, pre, "bodies", skel_xml, skeletons.profile(j), uncut=True)
        self._pose_file(j, rt, work, anim, reports, fps)
        self._step(5)
        if j.get("edit_as") == "oar":
            if not j.get("target_file"):
                raise ValueError("Pick the game animation the OAR mod replaces (Replaces).")
            return self._finish_oar(j, built, out_mod, work, mod, anim, t0)
        return self._finish_plain(j, built, out_mod, work, mod, anim, t0)

    def _edit_actors(self, j, rt, out_mod, work, mod, anim, t0):
        """Edit animation tab with characters (Import .glb... with several files; request, 2026-12-07: "We need to be
        able to input multiple glb files ... If it is the same, it chains the animations. If it is different, it
        loads another body"): each character's files joined into one animation on its own skeleton, then Cut / Hold,
        the Studio (characters 1 and 2), loop blend and chain as for one file; saved as .hkx files (one per
        character), an OAR mod (one character), an OStim scene (people only), or .glb files (Export .glb...)."""
        import adjust
        import animfile
        import skeletons
        actors = j["edit_actors"]
        if len(actors) > MAX_CHARACTERS:
            raise ValueError(f"Up to {MAX_CHARACTERS} characters (this has {len(actors)}).")
        self._step(3)
        skels, reads = [], []
        for ai, act in enumerate(actors):
            aj = animfile.actor_job(act)
            if aj["skeleton"]["profile"] == "custom" and not aj["skeleton"]["path"]:
                raise ValueError(f"Character {ai + 1}: pick its skeleton (Import .glb..., Other).")
            sk = self._skeleton_xml(dict(j, **aj))
            a = animfile.read_actor(act, sk, self.cfg["hkxc"], work, blend=float(j.get("chain_blend") or 0.5))
            skels.append(sk)
            reads.append(a)
            self.log(f"{animfile.actor_label(ai, act)}: {a['frames']} frames, {a['duration']:.2f} s "
                     f"({a['fps']:.0f} fps), {a['tracks']} bone tracks, {len(a['annotations'])} events"
                     + (f", {a['joined']} files joined" if a.get("joined") else ""))
            if a["note"]:
                self.log(f"   NOTE: {a['note']}")
        fps = reads[0]["fps"]
        reads = [animfile._resample(a, fps) for a in reads]
        j = dict(j, fps=fps)
        T = max(a["t"].shape[0] for a in reads)
        if len(reads) > 1 and any(a["t"].shape[0] != T for a in reads):
            self.log(f"the characters' lengths differ: the shorter ones hold their last pose to {(T - 1) / fps:.2f} s")
        acts = [animfile.hold_to(a, T) if len(reads) > 1 else (a["t"], list(a["q"])) for a in reads]
        same = all(s == skels[0] for s in skels)
        shown = acts if same else acts[:1]
        self._save_preview(work, reads[0]["names"], reads[0]["parents"], fps,
                           [(t.copy(), list(q), animfile.actor_sex(actors[i]), 0.5) for i, (t, q) in enumerate(shown)],
                           "scene" if len(shown) > 1 else "bodies", skels[0], animfile.actor_profile(actors[0]),
                           uncut=True)
        ch = []
        for which, last in (("from", True), ("into", False)):    # one chain file per character, on its skeleton
            ps = []
            for i, p in enumerate(adjust.chain_files(j, which)):
                if not os.path.exists(p):
                    raise ValueError(f"Chain: {p} isn't there any more. Pick it again, or Clear the chain.")
                ps.append(animfile.pose_of(p, skels[min(i, len(skels) - 1)], self.cfg["hkxc"],
                                           os.path.join(work, "chain"), last=last))
            ch.append(ps)
        done = []
        for ai, (a, (out_t, out_q)) in enumerate(zip(reads, acts)):
            self._step(3, ai / len(acts))
            names, parents, notes = a["names"], a["parents"], a["annotations"]
            out_t, out_q = out_t.copy(), list(out_q)
            if adjust.length_on(j):
                out_t, out_q, notes = adjust.apply_length(rt, names, parents, out_t, out_q, fps, j,
                                                          rest=rt.load_skeleton_rest(skels[ai])[2:],
                                                          annotations=notes, log=self.log if ai == 0 else None)
            n_out, p_out, out_t, out_q = self._studio(j, rt, names, parents, out_t, out_q, ai, {}, skeleton=skels[ai])
            lb = adjust.loop_frames(j, fps)
            if (lb > 0 and j.get("back_to_start") or not lb and j.get("loop_blend")) and ai == 0:
                self.log(adjust.loop_off_note(j))
            if lb > 0:
                out_q, out_t = rt.blend_to_start(out_q, out_t, lb)
            if ch[0] or ch[1]:
                one = [(out_t, out_q)]
                adjust.apply_chain(rt, n_out, p_out, one, fps, j, ch[0][ai:ai + 1] or [None],
                                   ch[1][ai:ai + 1] or [None], log=self.log if ai == 0 else None)
                out_t, out_q = one[0]
            done.append((n_out, p_out, out_t, out_q, notes))
        self._pose_file(j, rt, work, anim, [(f"character {ai + 1}", d[0], d[1], d[2], d[3])
                                            for ai, d in enumerate(done)], fps)
        if j.get("glb_export"):
            return self._edit_actors_glb(j, rt, skels, out_mod, work, done, fps, t0)
        many = len(actors) > 1
        built, keys = {}, []
        for ai, (n_out, p_out, out_t, out_q, notes) in enumerate(done):
            sex = animfile.actor_sex(actors[ai])
            key = f"{ai + 1}_{actors[ai].get('body') or sex}" if many else sex
            xml = os.path.join(work, f"{anim}_{key}.xml")
            rt.write_anim(xml, out_t, out_q, fps, annotations=notes)
            chk = rt.check(n_out, p_out, out_t, out_q, fps)
            self._step(4)
            self.log(f"character {ai + 1} ({actors[ai].get('body')}): {len(out_t)} frames, "
                     f"{(len(out_t) - 1) / fps:.2f} s | max step {chk['max_step_deg']:.1f} deg/frame "
                     f"({chk['max_step_bone']})")
            if chk["max_step_deg"] > j.get("max_step_warn", 25.0):
                self.log(f"   WARNING: fast motion ({chk['max_step_deg']:.0f} deg/frame on {chk['max_step_bone']}). "
                         "Fine for spins and the original's own fast moves; check it in the 3D preview.")
            built[key] = (xml, {}, chk)
            keys.append(key)
        self._step(5)
        how = j.get("edit_as", "animation")
        if how == "ostim":
            return self._edit_actors_ostim(j, actors, built, keys, out_mod, work, mod, anim,
                                           (max(len(d[2]) for d in done) - 1) / fps, t0)
        if how == "oar" and many:
            raise ValueError("An OAR mod replaces one game animation for everyone: with several characters, save as "
                             ".hkx files or an OStim scene.")
        if many and j.get("vanilla_replace"):
            self.log("NOTE: vanilla replacement is for one character: not placed")
            j = dict(j, vanilla_replace=False)
        j = dict(j, **animfile.actor_job(actors[0]))
        if how == "oar":
            if not j.get("target_file"):
                raise ValueError("Pick the game animation the OAR mod replaces (Replaces).")
            return self._finish_oar(j, built, out_mod, work, mod, anim, t0)
        return self._finish_plain(j, built, out_mod, work, mod, anim, t0)

    def _edit_actors_glb(self, j, rt, skels, out_mod, work, done, fps, t0):
        """Export .glb... with characters: one .glb per character (<name>_1.glb, <name>_2.glb ...; one character:
        the name picked)."""
        import gltfanim
        dst = os.path.abspath(j["glb_export"])
        if not dst.lower().endswith(gltfanim.EXTS):
            dst += ".glb"
        stem, ext = os.path.splitext(dst)
        outs = []
        for ai, (n_out, p_out, out_t, out_q, notes) in enumerate(done):
            path = dst if len(done) == 1 else f"{stem}_{ai + 1}{ext}"
            _n, _p, rest_t, rest_q = rt.load_skeleton_rest(skels[ai], full=len(n_out) > rt.N_TRACKS)
            gltfanim.write_glb(path, n_out, p_out, out_t, out_q, fps, rest_t, rest_q, notes,
                               os.path.splitext(os.path.basename(path))[0])
            self.log(f"Blender file: {path} ({len(out_t)} frames, {len(notes)} events)")
            outs.append(path)
        self.log(f"In Blender: set Frame Rate to {fps:.0f}, then File > Import > glTF 2.0 (tick Disable Bone Shape), "
                 "once per file.")
        try:
            os.rmdir(out_mod)                    # the (empty) mod folder: an export makes no mod
        except OSError:
            pass
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(glb=outs[0], glbs=outs, mod_dir=os.path.dirname(dst), work_dir=work,
                           seconds=round(time.time() - t0))
        self.log(f"=== DONE in {self.result['seconds']} s: " + ", ".join(os.path.basename(p) for p in outs))
        return self.result

    def _edit_actors_ostim(self, j, actors, built, keys, out_mod, work, mod, anim, length, t0):
        """Edit animation tab saved as an OStim scene: the characters as its actors, in their order (people only)."""
        import animfile
        import ostim_pack
        if any(animfile.actor_sex(a) == "beast" for a in actors):
            raise ValueError("An OStim scene is for people: every character must be Male or Female (save beasts as "
                             ".hkx files).")
        if len(actors) > ostim_pack.MAX_ACTORS:
            raise ValueError(f"An OStim scene has 1 to {ostim_pack.MAX_ACTORS} actors (OStim's own menus go up to "
                             f"{ostim_pack.MAX_ACTORS}): save {len(actors)} characters as .hkx files.")
        pack = safe_name(f"AR27_{anim}")
        hkx_files = []
        for key in keys:
            xml = built[key][0]
            hkx = os.path.join(work, f"{pack}_{key}.hkx")
            self._run([self.cfg["hkxc"], "convert", "-i", xml, "-o", hkx, "-v", "amd64"], self._env(), "convert")
            hkx_files.append(hkx)
        self._step(6)
        sexes = [animfile.actor_sex(a) for a in actors]
        title = j.get("scene_name") or f"AR27 {anim}"
        res = ostim_pack.write_pack(
            out_mod, pack, title, hkx_files, sexes, length,
            lambda x, h: self._run([self.cfg["hkxc"], "convert", "-i", x, "-o", h, "-v", "amd64"], self._env(),
                                   "convert"),
            work, "made with AR27", intent=j.get("ostim_intent", "platonic"),
            description=j.get("ostim_description", ""))
        self.result.update(hkx=res["hkx"], ostim_hub=res["ostim_hub"])
        if j.get("blender_le"):
            self._blender_export(j, out_mod, hkx_files, work)
        self._step(7)
        self.result["zip"] = ostim_pack.make_mod_zip(out_mod, self.log)
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(mod_dir=out_mod, work_dir=work, seconds=round(time.time() - t0), ostim_scene=pack)
        self.log(f"=== DONE in {self.result['seconds']} s: OStim scene '{pack}'. Install {mod}.zip with your mod "
                 f"manager, then RUN PANDORA.")
        return self.result

    def _edit_glb(self, j, rt, skel_xml, out_mod, work, anim, names, parents, out_t, out_q, fps, notes, t0):
        """Edit animation tab, "Export .glb...": the edited animation (Studio, Cut / Hold, loop blend, chain: what
        Save edited animation would write) as one .glb for Blender, nothing else (request, 2026-12-07: "a button for
        importing and exporting .glb files. This is big for creators.")."""
        import gltfanim
        _n, _p, rest_t, rest_q = rt.load_skeleton_rest(skel_xml, full=len(names) > rt.N_TRACKS)
        dst = os.path.abspath(j["glb_export"])
        if not dst.lower().endswith(gltfanim.EXTS):
            dst += ".glb"
        chk = rt.check(names, parents, out_t, out_q, fps)
        self.log(f"{len(out_t)} frames, {(len(out_t) - 1) / fps:.2f} s | max step {chk['max_step_deg']:.1f} deg/frame "
                 f"({chk['max_step_bone']})")
        gltfanim.write_glb(dst, names, parents, out_t, out_q, fps, rest_t, rest_q, notes,
                           os.path.splitext(os.path.basename(dst))[0])
        self.log(f"Blender file: {dst} ({len(notes)} events). In Blender: set Frame Rate to {fps:.0f}, then File > "
                 "Import > glTF 2.0 (tick Disable Bone Shape).")
        try:
            os.rmdir(out_mod)                    # the (empty) mod folder: an export makes no mod
        except OSError:
            pass
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(glb=dst, mod_dir=os.path.dirname(dst), work_dir=work, seconds=round(time.time() - t0))
        self.log(f"=== DONE in {self.result['seconds']} s: {os.path.basename(dst)}")
        return self.result

    def _finish_oar(self, j, built, out_mod, work, mod, anim, t0):
        """OAR mod tab (and Edit animation saved as an OAR mod): convert, place in the OAR submod, configs, README,
        Blender extras, zip."""
        import skeletons
        oar_root = os.path.join(out_mod, skeletons.anim_dir(j), "OpenAnimationReplacer", safe_name(mod))
        sub = os.path.join(oar_root, f"{int(j['oar_priority'])}_{anim}")
        for body, (xml, info, chk) in built.items():
            hkx = os.path.join(work, f"{anim}_{body}.hkx")
            self._run([self.cfg["hkxc"], "convert", "-i", xml, "-o", hkx, "-v", "amd64"], self._env(), "convert")
            self._step(6)
            dst = os.path.join(sub, j["target_file"]) if body == "beast" else os.path.join(sub, body,
                                                                                           j["target_file"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(hkx, dst)
            if j.get("write_loose_files"):
                for loose in self._loose_paths(j, out_mod, body):
                    os.makedirs(os.path.dirname(loose), exist_ok=True)
                    shutil.copy2(hkx, loose)
            self.result.setdefault("hkx", {})[body] = dst
        self._write_oar_configs(oar_root, sub, mod, anim, j)
        self._write_readme(out_mod, mod, anim, j, built)
        # 8 extras
        self._step(7)
        if j.get("blender_le"):
            self._blender_export(j, out_mod, [os.path.join(work, f"{anim}_{b}.hkx") for b in built], work)
        import ostim_pack
        self.result["zip"] = ostim_pack.make_mod_zip(out_mod, self.log)
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(mod_dir=out_mod, work_dir=work, seconds=round(time.time() - t0))
        self.log(f"=== DONE in {self.result['seconds']} s. Install {mod}.zip with your mod manager, "
                 f"then RUN PANDORA.")
        return self.result

    @staticmethod
    def _licence_lines(j):
        """The README's note. An edited animation: the original author's work (their permission to share). From a
        video: nothing (request, 2026-12-06: the licence and notice live in AR27, on GitHub and on Nexus, "but not in the
        produced packs"; nothing in a mod names the trackers or says it came from a video)."""
        if j.get("output") == "edit":
            return ["Edited with AR27 from an existing animation. The original animation belongs to its author: you need",
                    "their permission to share or upload this edited version."]
        return []

    def _finish_plain(self, j, built, out_mod, work, mod, anim, t0):
        """Animation tab: plain .hkx files (<anim>_male.hkx / _female.hkx) in the output folder, optionally also
        placed at the vanilla path (loose) so the folder installs as a simple replacer."""
        plain = {}
        for body, (xml, info, chk) in built.items():
            hkx = os.path.join(work, f"{anim}_{body}.hkx")
            self._run([self.cfg["hkxc"], "convert", "-i", xml, "-o", hkx, "-v", "amd64"], self._env(), "convert")
            self._step(6)
            dst = os.path.join(out_mod, f"{anim}_{body}.hkx")
            shutil.copy2(hkx, dst)
            plain[body] = dst
            if j.get("vanilla_replace") and j.get("target_file"):
                for loose in self._loose_paths(j, out_mod, body):
                    os.makedirs(os.path.dirname(loose), exist_ok=True)
                    shutil.copy2(hkx, loose)
                    self.log(f"vanilla replacement: {os.path.relpath(loose, out_mod)}")
        lines = [mod, "=" * len(mod), "",
                 f"Animation made with AR27 on {datetime.date.today()}.",
                 "Files: " + ", ".join(os.path.basename(p) for p in plain.values()) + " (Skyrim SE, XPMSSE skeleton)."]
        if j.get("vanilla_replace") and j.get("target_file"):
            lines += ["", f"Also placed as a vanilla replacement for {j['target_file']} (male: meshes/actors/character/"
                      f"animations/, female: .../animations/female/). Install this folder as a mod, then RUN PANDORA "
                      f"(or Nemesis). Any OAR mod for the same animation wins over it."]
        lines += [""] + self._licence_lines(j)
        with open(os.path.join(out_mod, "README_AR27.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        self._step(7)
        if j.get("blender_le"):
            self._blender_export(j, out_mod, [os.path.join(work, f"{anim}_{b}.hkx") for b in built], work)
        if j.get("make_zip"):
            import ostim_pack
            self.result["zip"] = ostim_pack.make_mod_zip(out_mod, self.log)
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(mod_dir=out_mod, work_dir=work, seconds=round(time.time() - t0), plain=plain,
                           vanilla=bool(j.get("vanilla_replace") and j.get("target_file")))
        self.log(f"=== DONE in {self.result['seconds']} s: " + ", ".join(os.path.basename(p) for p in plain.values()))
        return self.result

    def _finish_ostim(self, j, rt, body_pkl, hands_pkl, clip, out_mod, work, mod, anim, order, sex, t0):
        """Retarget every actor in one shared scene frame, check, preview, convert, and package for OStim NG:
        meshes/actors/character/animations/<pack>/ (FNIS list for Pandora/Nemesis + one .hkx per actor) and
        SKSE/Plugins/OStim/scenes/AR27/<pack>.json. Event names: <animation>_<actor index> (as OStim packs use)."""
        fps = j.get("fps", 30.0)
        self._step(3)
        scene = rt.pair_scene(body_pkl, order, self.cfg["skeleton_xml"], level=j.get("level", "auto"))
        if scene["gap"] is not None:
            g = scene["gap"]
            self.log(f"scene: partners {g.min() / 70:.2f}-{g.max() / 70:.2f} m apart (pelvis), level from "
                     f"{scene['level_src']}")
        else:
            self.log(f"scene: level from {scene['level_src']}")
        pack = safe_name(f"AR27_{anim}")
        # every actor first without the loop blend, then the corrections between actors, then the blend
        raw, infos, ua_cancel = [], [], []
        for ai, pid in enumerate(order):
            self._step(3, ai / len(order))
            tw = (j.get("tweaks") or {}).get(sex[pid]) or {}
            names, parents, out_t, out_q, info = rt.retarget(
                body_pkl, self.cfg["skeleton_xml"], fps, 0.0,
                airborne=j.get("airborne", True), hand_ik=j.get("hand_contact", True), hands_pkl=hands_pkl,
                hand_orient=j.get("hand_orient", True), body=sex[pid], tweaks=tw, person=pid, scene=scene,
                seat_lock=j.get("seat_lock", True))
            if info.get("seat_hold") not in (None, "off", "not seated"):
                self.log(f"actor {ai + 1}: {info['seat_hold']}")
            raw.append((out_t, out_q))
            infos.append(info)
            ua_cancel.append(tw.get("ua_cancel") if tw.get("ua_cancel") is not None else 0.5)
        self._save_preview(work, names, parents, fps, [(t.copy(), list(q), sex[order[i]], ua_cancel[i])
                                                        for i, (t, q) in enumerate(raw)], "scene", uncut=True)
        import adjust
        if adjust.length_on(j):                       # Cut / Hold after the (uncut) 3D preview data
            rest2 = rt.load_skeleton_rest(self.cfg["skeleton_xml"])[2:]
            raw = [adjust.apply_length(rt, names, parents, t, q, fps, j, rest=rest2,
                                       log=self.log if i == 0 else None)[:2] for i, (t, q) in enumerate(raw)]
        adjust.apply_partner(rt, names, parents, raw, fps, j, log=self.log)   # whole clip + Studio time ranges
        if len(raw) > 1 and j.get("partner_spacing", True):
            for line in rt.partner_spacing(names, parents, raw, fps):
                self.log(f"spacing: actors {line}")
        if len(raw) > 1 and j.get("partner_hands", True):
            _, _, rest_t, rest_q = rt.load_skeleton_rest(self.cfg["skeleton_xml"])
            for line in rt.partner_hands(names, parents, raw, rest_t, rest_q, ua_cancel):
                self.log(f"hand holds: {line}")
        built, actors, done = [], [], []
        for ai, pid in enumerate(order):
            out_t, out_q = raw[ai]
            n_out, p_out, out_t, out_q = self._studio(j, rt, names, parents, out_t, out_q, ai,
                                                      {"ua_cancel": ua_cancel[ai]})
            lb = adjust.loop_frames(j, fps)
            if lb > 0 and j.get("back_to_start") and ai == 0:
                self.log(adjust.loop_off_note(j))
            if not lb and j.get("loop_blend") and ai == 0:
                self.log(adjust.loop_off_note(j))
            if lb > 0:
                out_q, out_t = rt.blend_to_start(out_q, out_t, lb)
            done.append((n_out, p_out, out_t, out_q))
        ch_from, ch_into = self._chain_poses(j, self.cfg["skeleton_xml"], work)
        if ch_from or ch_into:                        # one floor move for the whole scene, then each actor's seam
            groups = {}
            for ai, d in enumerate(done):             # actors with 116 tracks (All bones) and 99 are kept apart
                groups.setdefault(len(d[0]), []).append(ai)
            for ais in groups.values():
                acts1 = [(done[ai][2], done[ai][3]) for ai in ais]
                adjust.apply_chain(rt, done[ais[0]][0], done[ais[0]][1], acts1, fps, j,
                                   [ch_from[ai] if ai < len(ch_from) else None for ai in ais],
                                   [ch_into[ai] if ai < len(ch_into) else None for ai in ais], log=self.log)
                for ai, (t_, q_) in zip(ais, acts1):
                    done[ai] = (done[ai][0], done[ai][1], t_, q_)
        self._pose_file(j, rt, work, anim, [(f"actor {ai + 1}", d[0], d[1], d[2], d[3]) for ai, d in enumerate(done)],
                        fps)
        for ai, pid in enumerate(order):
            info = infos[ai]
            n_out, p_out, out_t, out_q = done[ai]
            xml = os.path.join(work, f"{pack}_A{ai}.xml")
            rt.write_anim(xml, out_t, out_q, fps)
            chk = rt.check(n_out, p_out, out_t, out_q, fps)
            self._step(4)
            self.log(f"actor {ai + 1} ({sex[pid]}, person id {pid}): {len(out_t)} frames, {(len(out_t) - 1) / fps:.1f} s | "
                     f"max step {chk['max_step_deg']:.1f} deg/frame ({chk['max_step_bone']})")
            if chk["max_step_deg"] > j.get("max_step_block", 45.0):
                raise RuntimeError(f"actor {ai + 1}: a bone jumps {chk['max_step_deg']:.0f} deg in one frame "
                                   f"({chk['max_step_bone']}). That's a flip; not exporting.")
            built.append((xml, info))
            actors.append((out_t[:, :len(names)], out_q[:len(names)], f"{ai + 1}{'M' if sex[pid] == 'male' else 'F'}"))
        if j.get("preview", True):
            pv = os.path.join(work, f"{anim}_scene_preview.mp4")
            rt.preview_group(pv, names, parents, actors, fps, clip)
            self.log(f"preview: {pv}")
        # convert + package (shared with the "test pack from .hkx" tool: ostim_pack.py)
        self._step(5)
        hkx_files = []
        for ai, (xml, info) in enumerate(built):
            hkx = os.path.join(work, f"{pack}_A{ai}.hkx")
            self._run([self.cfg["hkxc"], "convert", "-i", xml, "-o", hkx, "-v", "amd64"], self._env(), "convert")
            hkx_files.append(hkx)
        self._step(6)
        import ostim_pack
        title = j.get("scene_name") or f"AR27 {anim}"
        res = ostim_pack.write_pack(
            out_mod, pack, title, hkx_files, [sex[pid] for pid in order], built[0][1]["duration"],
            lambda x, h: self._run([self.cfg["hkxc"], "convert", "-i", x, "-o", h, "-v", "amd64"], self._env(),
                                   "convert"),
            work, "made with AR27",                        # no "fromvideo" tag: nothing about the source (privacy)
            intent=j.get("ostim_intent", "platonic"), description=j.get("ostim_description", ""),
            any_sex=[bool((j.get("person_any") or {}).get(str(pid))) for pid in order])
        self.result.update(hkx=res["hkx"], ostim_hub=res["ostim_hub"])
        if j.get("blender_le"):
            self._blender_export(j, out_mod, hkx_files, work)
        self._step(7)
        self.result["zip"] = ostim_pack.make_mod_zip(out_mod, self.log)
        self._progress_cb(len(STEPS), "done", 1.0)
        self.result.update(mod_dir=out_mod, work_dir=work, seconds=round(time.time() - t0), ostim_scene=pack)
        self.log(f"=== DONE in {self.result['seconds']} s: OStim scene '{pack}'. Install {mod}.zip with your mod "
                 f"manager, then RUN PANDORA.")
        return self.result

    def _write_oar_configs(self, oar_root, sub, mod, anim, j):
        with open(os.path.join(oar_root, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"name": mod, "author": "AR27", "description": f"Made with AR27 ({anim})."}, f,
                      indent=4)
        player = {"condition": "IsActorBase", "requiredVersion": "1.0.0.0",
                  "Actor base": {"pluginName": "Skyrim.esm", "formID": "7"}}
        conds = {"everyone": [], "player": [player], "npcs": [dict(player, negated=True)]}[j.get("oar_conditions", "everyone")]
        with open(os.path.join(sub, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"name": anim, "priority": int(j["oar_priority"]), "interruptible": True, "conditions": conds},
                      f, indent=4)

    def _write_readme(self, out_mod, mod, anim, j, built):
        lines = [f"{mod}", "=" * len(mod), "",
                 f"Made with AR27 on {datetime.date.today()}.",   # never the video's name (privacy)
                 f"Replaces: {j['target_file']} (via Open Animation Replacer, priority {j['oar_priority']}, "
                 f"conditions: {j.get('oar_conditions', 'everyone')})",
                 "Bodies: " + ", ".join(built), "",
                 "Install: install this folder with your mod manager, then RUN PANDORA (or Nemesis) and restart.",
                 "Requires: Skyrim SE/AE, XP32 Maximum Skeleton (XPMSSE), Open Animation Replacer.", ""]
        lines += self._licence_lines(j)
        old = os.path.join(out_mod, "README_vid2hkx.txt")       # its name before 0.1.0: replaced
        if os.path.exists(old):
            os.remove(old)
        with open(os.path.join(out_mod, "README_AR27.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(out_mod, "meta.ini"), "w", encoding="utf-8") as f:
            f.write(f"[General]\ngameName=SkyrimSE\nmodid=0\nversion=\ncomments=Made with AR27 ({anim})\n")
