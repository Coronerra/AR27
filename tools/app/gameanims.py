"""'Match a game animation' (Animation / OAR tabs): what a replacement for one of the game's animations must match,
read from the user's own game (nothing is shipped), and how to make our animation fit it.

What the game keeps where (checked in Skyrim SE's own files, 2026-11-30):
  - the animation file meshes\\actors\\character\\animations\\[male\\|female\\]<name>.hkx: its length and, for
    locomotion, footstep events (annotation track 0, e.g. FootLeft 0.0 / FootRight 0.333 in mt_runforward);
    locomotion comes per sex (male\\ and female\\ subfolders);
  - meshes\\animationdatasinglefile.txt (rebuilt by Pandora / Nemesis): per clip the gameplay events, e.g.
    1HM_AttackRight: preHitFrame 0.233, weaponSwing 0.333, HitFrame 0.367, attackStop 1.287. A replacement file
    doesn't change these, so a new attack must strike at the game's HitFrame time.
Fitting: retime our clip (start / hit / end markers in the tracked clip) to the game's length with the hit on the
game's HitFrame; face forward (the body's average facing turned to the actor's forward, +Y); in place (the travel
across the clip removed, for locomotion); footstep events copied."""
import os
import re
import subprocess
import tempfile

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

ANIM_DIR = r"meshes\actors\character\animations"
COMMON = [  # (label, file) offered first; any other game animation can be typed or picked from the full list
    ("Standing idle", "mt_idle.hkx"), ("Walk forward", "mt_walkforward.hkx"), ("Run forward", "mt_runforward.hkx"),
    ("Sprint", "mt_sprintforward.hkx"), ("Sneak idle", "sneakmtidle.hkx"),
    ("Idle, 1-hand weapon out", "1hm_idle.hkx"), ("1-hand attack right", "1hm_attackright.hkx"),
    ("1-hand attack left", "1hm_attackleft.hkx"), ("2-hand attack right", "2hm_attackright.hkx"),
    ("2-hand attack left", "2hm_attackleft.hkx"), ("Unarmed attack right", "h2h_attackright.hkx"),
    ("Unarmed attack left", "h2h_attackleft.hkx"),
]


class Catalog:
    """The game's third-person character animations (from Skyrim - Animations.bsa and loose / mod overrides)."""

    def __init__(self, res, hkxc, anim_dir=ANIM_DIR):
        self.res, self.hkxc, self.anim_dir = res, hkxc, anim_dir
        self.files = {}                                       # stem -> {"": path, "male": path, "female": path}
        idx = res._bsa_index()
        pre = anim_dir.lower().rstrip("\\") + "\\"
        for path in idx:
            if not path.startswith(pre) or not path.endswith(".hkx"):
                continue
            rest = path[len(pre):].split("\\")
            if len(rest) == 1:
                self.files.setdefault(rest[0][:-4], {})[""] = path
            elif len(rest) == 2 and rest[0] in ("male", "female"):
                self.files.setdefault(rest[1][:-4], {})[rest[0]] = path
        self._animdata = None

    def names(self):
        return sorted(self.files)

    def game_path(self, stem, sex):
        """The game's path for this animation and body (male / female), or the generic one."""
        v = self.files.get(stem.lower(), {})
        return v.get(sex) or v.get("")

    def placement(self, stem, sex):
        """Where a vanilla-path replacement goes, relative to the mod folder: per-sex folders when the game has them,
        else the male (default) file in animations\\ and the female one in animations\\female\\."""
        v = self.files.get(stem.lower(), {})
        if sex in v:
            return os.path.join(self.anim_dir, sex, stem + ".hkx")
        return os.path.join(self.anim_dir, "female", stem + ".hkx") if sex == "female" else os.path.join(
            self.anim_dir, stem + ".hkx")

    def animdata_events(self, stem):
        """Gameplay events [(time in the file, name)] for the clip named exactly like the file
        (animationdatasinglefile.txt; the Pandora / Nemesis output if the user has one, else the game's). An entry is:
        name, id, speed, crop start, crop end, count, events; times are from the crop start, so it is added. Picks
        the entry with a HitFrame if any. Clips named differently from their file (e.g. the unarmed attacks,
        H2H_RightHook) aren't found: the user can type the game's hit time."""
        if self._animdata is None:
            data, _ = self.res.find(r"meshes\animationdatasinglefile.txt")
            self._animdata = data.decode("cp1252", "replace").splitlines() if data else []
        def norm(x):          # 'WW AttackRight.hkx' (werewolf naming) == 'ww_attackright' == '1HM_AttackRight'
            return re.sub(r"\.hkx\d*$", "", re.sub(r"[\s_]", "", x.strip().lower()))
        lines, want, found = self._animdata, norm(stem), []
        for i, ln in enumerate(lines):
            if len(ln) > 80 or norm(ln) != want or i + 5 >= len(lines):
                continue
            try:
                crop = float(lines[i + 3].strip())
                n = int(lines[i + 5].strip())
            except ValueError:
                continue
            ev = []
            for e in lines[i + 6:i + 6 + n]:
                m = re.match(r"^\s*(.+):([0-9.]+)\s*$", e)
                if m:
                    ev.append((round(float(m.group(2)) + crop, 4), m.group(1)))
            found.append(ev)
        if not found:
            return []
        return next((e for e in found if any(n.lower() == "hitframe" for _, n in e)), found[0])

    def info(self, stem, sex, work_dir):
        """{duration, annotations [(t, text)], events [(t, name)], hit (s or None), path, loop (bool)} or None."""
        path = self.game_path(stem, sex)
        if not path:
            return None
        data, src = self.res.find(path)
        if not data:
            return None
        os.makedirs(work_dir, exist_ok=True)
        hk = os.path.join(work_dir, f"game_{stem}_{sex or 'any'}.hkx")
        xml = hk[:-4] + ".xml"
        with open(hk, "wb") as f:
            f.write(data)
        subprocess.run([self.hkxc, "convert", "-i", hk, "-o", xml, "-v", "xml"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with open(xml, encoding="utf-8", errors="replace") as f:
            txt = f.read()
        m = re.search(r'<hkparam name="duration">([0-9.]+)', txt)
        dur = float(m.group(1)) if m else 0.0
        notes = [(float(t), s) for t, s in re.findall(
            r'<hkparam name="time">([0-9.]+)</hkparam>\s*<hkparam name="text">([^<]*)</hkparam>', txt)]
        ev = self.animdata_events(stem)
        hit = next((t for t, n in ev if n.lower() == "hitframe"), None)
        loop = bool(re.search(r"(walk|run|sprint|idle)", stem.lower())) and hit is None
        return dict(duration=dur, annotations=notes, events=ev, hit=hit, path=path, source=src, loop=loop)


# ---------------- fitting our animation to the game's ----------------
def fit(names, parents, out_t, out_q, fps, m, target):
    """Make our clip fit the game's animation. m: job 'match' {start, end, hit, in_place, face_forward} (seconds of
    the tracked clip; end 0 = the clip's end); target: Catalog.info(). Returns (out_t, out_q, report lines)."""
    import retarget as rt
    idx = {n: i for i, n in enumerate(names)}
    com = idx["NPC COM [COM ]"]
    T = len(out_t)
    lines = []
    out_t = out_t.copy()
    out_q = list(out_q)
    if m.get("face_forward", True):
        wp = rt.fk_world(names, parents, out_t, out_q)[0]
        right = (wp[:, idx["NPC R Thigh [RThg]"]] - wp[:, idx["NPC L Thigh [LThg]"]])[:, :2].mean(0)
        fwd = np.array([-right[1], right[0]])                 # Z up: forward = up x right
        ang = np.arctan2(fwd[0], fwd[1])                       # angle from +Y (positive = turned toward +X)
        rz = R.from_rotvec([0, 0, ang])                        # turn it back onto +Y
        out_t[:, com] = rz.apply(out_t[:, com])
        out_q[com] = rz * out_q[com]
        lines.append(f"turned {np.degrees(ang):+.0f} deg to face forward")
    s0 = max(0.0, float(m.get("start") or 0.0))
    s1 = float(m.get("end") or 0.0) or (T - 1) / fps
    s1 = min(s1, (T - 1) / fps)
    if s1 - s0 < 0.1:
        raise ValueError("Match: the part of the clip to use is too short (check From / To).")
    D = float(target["duration"]) or (s1 - s0)
    n = int(round(D * fps)) + 1
    tau = np.linspace(0.0, D, n)
    hs, hd = m.get("hit"), target.get("hit")
    if hs not in (None, "") and hd is not None and s0 < float(hs) < s1 and 0 < hd < D:
        hs = float(hs)
        src = np.where(tau <= hd, s0 + tau / hd * (hs - s0), hs + (tau - hd) / (D - hd) * (s1 - hs))
        lines.append(f"hit at {hs:.2f} s of the clip lands on the game's HitFrame ({hd:.2f} s)")
    else:
        src = s0 + tau / D * (s1 - s0)
    fi = np.clip(src * fps, 0, T - 1)
    t_in = np.arange(T, dtype=float)
    new_q = [Slerp(t_in, q)(fi) for q in out_q]
    new_t = np.stack([np.stack([np.interp(fi, t_in, out_t[:, b, k]) for k in range(3)], -1)
                      for b in range(out_t.shape[1])], 1)
    lines.append(f"clip {s0:.2f}-{s1:.2f} s retimed to the game's {D:.3f} s ({n} frames)")
    if m.get("in_place", True):
        xy = new_t[:, com, :2]
        trend = xy[0] + np.outer(np.linspace(0, 1, n), xy[-1] - xy[0])
        new_t[:, com, :2] = xy - trend                        # no travel; the body's sway stays
        lines.append(f"in place: removed {np.linalg.norm(xy[-1] - xy[0]) * 1.4288:.0f} cm of travel")
    return new_t, new_q, lines
