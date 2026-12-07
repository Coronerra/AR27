"""The user's adjustments, applied the same way by the export (pipeline.py) and the 3D preview (preview3d.py):
the Partners sliders and the Studio, each for the whole clip and for the Studio's time ranges.

Job keys (each Studio actor dict may also hold "plant": ["L", "R"]: feet put on the ground, rt.plant_feet): partner_offset {on, distance, side, up, actors: [[x, y, z] cm per actor]} (whole clip); studio {on, mirror, actors: [{bone: [x,y,z]} x2],
ranges: [{start, end, fade (s), actors: [{...} x2], partner: [side, distance, up] (cm)}]}. A range is fully on from
start + fade to end - fade and eases in and out over the fades (smoothstep); ranges add to the whole-clip values."""
import numpy as np


def range_weight(T, fps, start, end, fade):
    """(T,) 0..1: how much of a range applies on each frame (smoothstep fades; none at the clip's own ends)."""
    t = np.arange(T) / float(fps)
    start, end, fade = float(start), float(end), max(0.0, float(fade))
    if end <= start:
        return np.zeros(T)
    fade = min(fade, (end - start) / 2)
    if fade <= 0:
        return ((t >= start) & (t <= end)).astype(float)
    a = np.clip((t - start) / fade, 0, 1)
    b = np.clip((end - t) / fade, 0, 1)
    # a range from the clip's first frame, or to its last, holds there instead of fading (request, 2026-12-05: a
    # drift fix from 2/3 of the way to the end must still apply on the last frame)
    if start <= 0.5 / fps:
        a[:] = 1.0
    if end >= (T - 1 - 0.5) / fps:
        b[:] = 1.0
    w = np.minimum(a, b)
    return w * w * (3 - 2 * w)                                   # smoothstep: no sudden start


# Length (request, 2026-12-05: "chop an animation off early or extend it"; e.g. a couple: cut before she sits back up,
# then hold her nuzzled in while the camera pans out; or let someone finish a punch on their own). Cut the finished
# animation (no re-tracking), then hold the first / last pose for a while, optionally breathing gently. The Studio's
# time ranges count on the result, so a range over a hold can pose a follow-through.
BREATH = {"NPC Spine1 [Spn1]": [-1.2, 0.0, 0.0], "NPC Spine2 [Spn2]": [-0.8, 0.0, 0.0]}   # degrees at full breath
BREATH_PERIOD, BREATH_FADE = 4.0, 0.8                                                   # seconds


def length_of(job):
    """(cut_start, cut_end, hold_start, hold_end) seconds from the job; cut_end 0 = to the end."""
    f = lambda k: max(0.0, float(job.get(k) or 0.0))
    return f("cut_start"), f("cut_end"), f("hold_start"), f("hold_end")


def length_on(job):
    return any(length_of(job))


def loop_frames(job, fps):
    """Frames of the loop blend (the end eased back into frame 0), or 0 when the last pose is held: a held ending
    is for a shot that stays put, and the blend would swing the people back toward the opening pose in the hold's
    last moments (request, 2026-12-05: "it's like it restores the cut material"). A cut end too: the user picked the
    moment it ends on, and the blend swung the people back to the opening pose there (request, 2026-12-06: "It puts
    them in the upright position, not cutting it from the moment I told it to")."""
    cs, ce, _hs, he = length_of(job)
    if chain_on(job):
        return 0
    if job.get("back_to_start"):
        # Back to start (request, 2026-12-06: "cut ... extend it with breathing 2 seconds ... the end button where it
        # automatically puts them back in place"): on request, ease back into the opening pose over the held last
        # pose (else over the loop blend's time, at least BACK_MIN s), so the loop joins with no jump
        sec = he if he > 0 else max(BACK_MIN, float(job.get("loop_blend") or 0.0))
        return int(round(sec * float(fps)))
    if he > 0 or ce > 0:
        return 0
    return int(round(max(0.0, float(job.get("loop_blend") or 0.0)) * float(fps)))


BACK_MIN = 0.5       # s: Back to start without a hold eases over at least this much of the clip's end


LOOP_OFF_NOTE = "loop blend: off (the last pose is held)"
LOOP_OFF_CUT = "loop blend: off (cut: it ends on the moment you picked)"


def loop_off_note(job):
    """Why the loop blend is off (the log line)."""
    if chain_on(job):
        return "loop blend: off (chained: the ends meet the other animations)"
    if job.get("back_to_start"):
        return "back to start: the end eases into the opening pose"
    return LOOP_OFF_NOTE if length_of(job)[3] > 0 else LOOP_OFF_CUT


# Chaining (request, 2026-12-05: "what if you want to chain animations ... I would need to know the exact coordinates
# where the first clip ended and be able to line up the second clip with those coordinates exact"). Job keys:
# chain_from [files, one per actor]: this clip starts exactly where they end; chain_into [files]: this clip ends
# exactly where they start; chain_blend (s): how long the clip eases from / into their pose. Every animation's
# coordinates are the scene's: 0, 0, 0 is the scene centre on the floor (OStim puts every scene's actors there), so
# matching the numbers is matching the game.
CHAIN_BLEND = 0.5
CHAIN_COM = "NPC COM [COM ]"
CHAIN_PELVIS = "NPC Pelvis [Pelv]"
CHAIN_SIDE = ("NPC L Thigh [LThg]", "NPC R Thigh [RThg]")
CHAIN_SLIDE_WARN = 40.0     # cm the hips travel at the seam before the log warns


def chain_files(job, which):
    """The files of chain_from (which="from") or chain_into ("into"): a list, or one string split at "|"."""
    v = job.get("chain_" + which) or []
    if isinstance(v, str):
        v = v.split("|")
    return [str(p).strip().strip('"') for p in v if str(p).strip()]


def chain_on(job):
    return bool(chain_files(job, "from") or chain_files(job, "into"))


def facing_deg(wp_f, idx):
    """Which way a person faces at one frame, degrees: 0 = the game's forward (+Y), + = turned to the left."""
    side = wp_f[idx[CHAIN_SIDE[1]], :2] - wp_f[idx[CHAIN_SIDE[0]], :2]
    fx, fy = -side[1], side[0]
    return float(np.degrees(np.arctan2(-fx, fy)))


def _target(names, t, q, f, pose):
    """The seam's pose on this skeleton: the other file's bones by name, this clip's own for the rest."""
    tt = t[f].copy()
    qq = np.stack([q[b][f].as_quat() for b in range(len(names))])
    where = {n: i for i, n in enumerate(pose["names"])}
    hit = 0
    for b, n in enumerate(names):
        i = where.get(n)
        if i is not None:
            tt[b], qq[b] = pose["t"][i], pose["q"][i]
            hit += 1
    return tt, qq, hit


def _world1(rt, names, parents, tt, qq):
    from scipy.spatial.transform import Rotation as R
    wp, _ = rt.fk_world(names, parents, tt[None], [R.from_quat(qq[b][None]) for b in range(len(names))])
    return wp[0]


def _ease(rt, t, q, tt, qq, frames, w):
    """Blend frames toward the pose (tt, qq) by weight w (1 = exactly the pose)."""
    from scipy.spatial.transform import Rotation as R
    for b in range(t.shape[1]):
        a = q[b].as_quat()
        g = np.repeat(qq[b][None], len(frames), 0)
        sub = a[frames]
        g[(sub * g).sum(1) < 0] *= -1                       # shortest arc
        m = (1 - w)[:, None] * sub + w[:, None] * g
        a[frames] = m / np.linalg.norm(m, axis=1, keepdims=True)
        q[b] = R.from_quat(a)
        t[frames, b] = (1 - w)[:, None] * t[frames, b] + w[:, None] * tt[b]


def apply_chain(rt, names, parents, acts, fps, job, poses_from=None, poses_into=None, log=None):
    """Line this clip up with the animations before (poses_from: their last poses) and after it (poses_into: their
    first poses), one per actor (None = that actor isn't chained). 1. The whole scene is moved and turned on the
    floor (never up or down) so the people start where the earlier clip left them (else end where the next one
    begins). 2. Each actor eases from that pose over the first chain_blend s (and into the next one over the last),
    so the seam is exact: every bone, position and turn. acts: [(t, q)], changed in place. Returns log lines."""
    from scipy.spatial.transform import Rotation as R
    lines = []
    idx = {n: i for i, n in enumerate(names)}
    if not acts or CHAIN_PELVIS not in idx or any(s not in idx for s in CHAIN_SIDE):
        return lines
    F = acts[0][0].shape[0]
    blend = float(job.get("chain_blend") if job.get("chain_blend") not in (None, "") else CHAIN_BLEND)
    poses_from, poses_into = list(poses_from or []), list(poses_into or [])
    both = any(poses_from) and any(poses_into)
    n = int(round(max(1.0 / fps, blend) * fps))
    n = max(1, min(n, (F - 1) // 2 if both else F - 1))
    # 1. one floor move + turn for the whole scene (from the clip before; else the one after)
    anchor, f0 = (poses_from, 0) if any(poses_from) else (poses_into, F - 1)
    pel = idx[CHAIN_PELVIS]
    yaws, pairs = [], []
    for ai, (t, q) in enumerate(acts):
        pose = anchor[ai] if ai < len(anchor) else None
        if pose is None:
            continue
        tt, qq, _hit = _target(names, t, q, f0, pose)
        w_new = _world1(rt, names, parents, t[f0], np.stack([q[b][f0].as_quat() for b in range(len(names))]))
        w_old = _world1(rt, names, parents, tt, qq)
        d = facing_deg(w_old, idx) - facing_deg(w_new, idx)
        yaws.append((d + 180.0) % 360.0 - 180.0)
        pairs.append((w_old[pel, :2], w_new[pel, :2]))
    if pairs:
        yaw = float(np.degrees(np.arctan2(np.mean(np.sin(np.radians(yaws))), np.mean(np.cos(np.radians(yaws))))))
        rz = R.from_euler("z", yaw, degrees=True)
        m2 = rz.as_matrix()[:2, :2]
        shift = np.mean([o - m2 @ nw for o, nw in pairs], axis=0)
        mover = idx.get(CHAIN_COM, 0)
        root = [b for b, p in enumerate(parents) if p < 0]
        for t, q in acts:                       # the COM carries the body (the root stays as the game expects it)
            ok = (parents[mover] in root and
                  all(np.allclose(q[r].as_quat()[:, :3], 0, atol=1e-4) and np.allclose(t[:, r], 0, atol=1e-3)
                      for r in root))
            for b in ([mover] if ok else root):
                q[b] = rz * q[b]
                t[:, b] = rz.apply(t[:, b])
                t[:, b, :2] += shift
        moved = float(np.linalg.norm(shift)) * rt.CM_PER_UNIT
        which = "start where the clip before ends" if anchor is poses_from else "end where the next clip starts"
        lines.append(f"chain: the scene moved {moved:.0f} cm and turned {yaw:+.0f} deg on the floor to {which}")
    # 2. each actor eases from / into the other file's exact pose
    s = np.arange(n) / float(n)
    mj = s ** 3 * (10 - 15 * s + 6 * s * s)            # minimum jerk, as the pose keys
    for which, poses, frames in (("from", poses_from, np.arange(n)), ("into", poses_into, F - 1 - np.arange(n))):
        for ai, (t, q) in enumerate(acts):
            pose = poses[ai] if ai < len(poses) else None
            if pose is None:
                continue
            f = int(frames[0])
            tt, qq, hit = _target(names, t, q, f, pose)
            gap = float(np.linalg.norm(_world1(rt, names, parents, tt, qq)[pel] - rt.fk_world(
                names, parents, t[f:f + 1], [q[b][f:f + 1] for b in range(len(names))])[0][0, pel])) * rt.CM_PER_UNIT
            _ease(rt, t, q, tt, qq, frames, 1.0 - mj)
            lines.append(f"chain: actor {ai + 1} {'starts from the end of' if which == 'from' else 'ends in the start of'} "
                         f"{pose.get('name', 'the other file')} ({hit} bones; the hips were {gap:.0f} cm apart, "
                         f"eased over {n / fps:.2f} s)")
            if gap > CHAIN_SLIDE_WARN:
                lines.append(f"   WARNING: actor {ai + 1} travels {gap:.0f} cm in {n / fps:.2f} s at the seam: the two "
                             f"animations put this person in different places. A longer ease (Chain: ease ___ s) "
                             f"softens it; the Partners sliders or the arrows move them closer.")
    if log:
        for line in lines:
            log(line)
    return lines


def pose_report(rt, names, parents, acts, fps, labels, title=""):
    """Text: every bone's position (cm) and turn at the first and last frame of each actor, in the scene's
    coordinates (0, 0, 0 = the scene centre on the floor). For lining animations up by hand, or checking a chain."""
    idx = {n: i for i, n in enumerate(names)}
    out = [f"AR27 pose report{': ' + title if title else ''}",
           "Coordinates in cm from the scene centre on the floor (OStim puts every actor of a scene there):",
           "X = right, Y = forward (the way the game's characters face), Z = up. Turn = the bone's world rotation,",
           "degrees about X, Y, Z (extrinsic). Facing: 0 = forward (+Y), + = turned to the left.", ""]
    for (t, q), lab in zip(acts, labels):
        wp, wq = rt.fk_world(names, parents, t, q)
        F = t.shape[0]
        for f, when in ((0, "first frame"), (F - 1, "last frame")):
            face = facing_deg(wp[f], idx) if all(s in idx for s in CHAIN_SIDE) else 0.0
            out.append(f"== {lab}, {when} (frame {f}, {f / fps:.2f} s); facing {face:+.1f} deg")
            for b, nm in enumerate(names):
                x, y, z = wp[f, b] * rt.CM_PER_UNIT
                ex, ey, ez = wq[b][f].as_euler("xyz", degrees=True)
                out.append(f"{nm:34s} X {x:+8.1f}  Y {y:+8.1f}  Z {z:+8.1f} cm   turn {ex:+7.1f} {ey:+7.1f} {ez:+7.1f}")
            out.append("")
    return "\n".join(out)


def src_time(job, t):
    """A time on the made animation's timeline (after the cut and the first hold) -> the same moment in the
    uncut animation, seconds (for "Cut ... here" in the 3D view)."""
    cs, ce, hs, _he = length_of(job)
    t = max(0.0, t - hs)
    if ce > cs:
        t = min(t, ce - cs)
    return cs + t


def apply_length(rt, names, parents, t, q, fps, job, rest=None, annotations=None, log=None):
    """Cut, then hold. t (T, B, 3), q list of B Rotation stacks. Returns (t, q, annotations); annotations
    [(time s, text)] are moved with the cut and the first hold (those cut away are dropped). rest = (rest_t, rest_q)
    for the breathing (None: a still hold)."""
    from scipy.spatial.transform import Rotation as R
    cs, ce, hs, he = length_of(job)
    T = len(t)
    if not (cs or ce or hs or he) or T < 2:
        return t, q, annotations
    a = min(int(round(cs * fps)), T - 2)
    b = T if ce <= 0 else int(round(ce * fps)) + 1
    b = max(a + 2, min(b, T))
    t, q = t[a:b].copy(), [qq[a:b] for qq in q]
    if a or b < T:
        log and log(f"length: cut to {a / fps:.2f}-{(b - 1) / fps:.2f} s of the made animation "
                    f"({(b - a - 1) / fps:.2f} s)")
    n0, n1 = int(round(hs * fps)), int(round(he * fps))
    if n0 or n1:
        t = np.concatenate([np.repeat(t[:1], n0, 0), t, np.repeat(t[-1:], n1, 0)])
        q = [R.from_quat(np.concatenate([np.repeat(qq[:1].as_quat(), n0, 0), qq.as_quat(),
                                         np.repeat(qq[-1:].as_quat(), n1, 0)])) for qq in q]
        breathe = job.get("hold_breathe", True) and rest is not None
        if breathe:
            w = np.zeros(len(t))
            for start, n, rev in ((0, n0, True), (len(t) - n1, n1, False)):
                if n <= 0:
                    continue
                tau = np.arange(1, n + 1) / fps                 # seconds from where the motion meets the hold
                ww = np.sin(2 * np.pi * tau / BREATH_PERIOD) * np.minimum(1.0, tau / BREATH_FADE)
                w[start:start + n] = ww[::-1] if rev else ww
            rt.studio_apply(names, parents, t, q, rest[0], rest[1], BREATH, weight=w)
        parts = ([f"first pose held {n0 / fps:.1f} s"] if n0 else []) + ([f"last pose held {n1 / fps:.1f} s"] if n1
                                                                          else [])
        log and log(f"length: {', '.join(parts)}" + (", breathing" if breathe else ", still") +
                    f"; now {(len(t) - 1) / fps:.2f} s")
    if annotations:
        lo, hi = a / fps, (b - 1) / fps
        annotations = [(round(tm - lo + n0 / fps, 4), txt) for tm, txt in annotations if lo - 1e-6 <= tm <= hi + 1e-6]
    return t, q, annotations


def ranges(job):
    """The Studio's time ranges (only when the Studio is ticked)."""
    st = job.get("studio") or {}
    return [r for r in (st.get("ranges") or []) if st.get("on")]


def apply_partner(rt, names, parents, acts, fps, job, log=None):
    """Partners position: the whole-clip sliders (pair closer / sideways, then each actor's own X / Y / Z), then each
    range's own partner values. acts: [(t, q)], in place."""
    po = job.get("partner_offset") or {}
    if po.get("on"):
        if len(acts) >= 2:
            for line in rt.partner_offset(names, parents, acts, fps, float(po.get("distance") or 0),
                                          float(po.get("side") or 0), float(po.get("up") or 0)):
                log and log(f"partner position: {line}")
        for line in rt.actor_offsets(names, acts, po.get("actors") or []):
            log and log(f"actor position: {line}")
    if len(acts) < 2:
        return
    T = min(len(t) for t, _ in acts)
    for i, r in enumerate(ranges(job), start=1):
        side, dist, up = (float(v or 0) for v in (r.get("partner") or [0, 0, 0]))
        if side or dist or up:
            w = range_weight(T, fps, r.get("start", 0), r.get("end", 0), r.get("fade", 0))
            for line in rt.partner_offset(names, parents, acts, fps, dist, side, up, weight=w):
                log and log(f"partner position, range {i} ({r.get('start', 0):.1f}-{r.get('end', 0):.1f} s): {line}")


def sway_of(rt, offs, T, fps, t0=0.0, weight=None):
    """(offsets {bone: degrees}, weight (T,)) for an adjustment's sway rows, or (None, None). The weight is a sine
    that starts at 0 at t0 (the range's start: no jump), times the range's own weight."""
    sw = {n[:-len(rt.SWAY_SUFFIX)]: v for n, v in (offs or {}).items()
          if n.endswith(rt.SWAY_SUFFIX) and any(float(c or 0) for c in v)}
    if not sw:
        return None, None
    tm = (offs or {}).get(rt.SWAY_TIMING) or [0, 0, 0]
    period = abs(float(tm[0] or 0)) or rt.SWAY_PERIOD
    off = float(tm[1] or 0)
    tt = np.arange(T) / float(fps)
    w = np.sin(2 * np.pi * (tt - t0 - off) / max(0.2, period))
    return sw, (w if weight is None else w * weight)


# Pose keys (request, 2026-12-05: "go to the end of the time frame, move the bones into the position I want ... enter
# the beginning point ... the program fills in the differences in natural body movement"). A range with "key" (s):
# nothing before its start, the move from start to key, the pose held after the key (to the range's end, easing out
# over fade when that is before the clip's end). Natural motion, scaled by "natural" (0..1, default 0.5):
# - minimum-jerk easing (slow start, fast middle, slow arrival), as human reaches move;
# - overlap: the bones nearer the body lead, the ones further out follow (shoulder, then elbow, then wrist, fingers),
#   each a little later, all arriving by the key;
# - a small settle: a touch past the pose just after arriving, then back (at most ~3 % of the move).
KEY_DELAY_MAX, KEY_SETTLE, KEY_OVERSHOOT = 0.1, 0.4, 0.08     # s per level, s, fraction at natural 1


def key_level(name):
    """How far out a Studio row's bone is (0 = body / hips / spine / clavicle / thigh ... 4 = fingers; a chain of
    extra bones, e.g. LeftWing1-5 or SkirtFBone01-03: its number - 1)."""
    import re
    if not name.startswith("NPC ") or " Item" in name:
        m = re.search(r"(\d+)$", name.split(" (")[0])
        return min(4, max(0, int(m.group(1)) - 1)) if m else 0
    if "Finger" in name:
        return 4
    if "Hand" in name or "Toe" in name:
        return 3
    if "Forearm" in name or "Head" in name or "Foot" in name:
        return 2
    if "UpperArm" in name or "Neck" in name or "Calf" in name:
        return 1
    return 0


def key_curve(T, fps, start, key, natural=0.5):
    """(T,) 0 before start, minimum-jerk to 1 at key, then a small settle (natural > 0), then 1."""
    t = np.arange(T) / float(fps)
    if key <= start + 0.5 / fps:
        w = (t >= key).astype(float)
    else:
        u = np.clip((t - start) / (key - start), 0.0, 1.0)
        w = u ** 3 * (10 - 15 * u + 6 * u * u)
    x = (t - key) / KEY_SETTLE
    m = (x > 0) & (x < 1)
    w[m] += KEY_OVERSHOOT * float(natural) * np.sin(np.pi * x[m]) * (1 - x[m])
    return w


def key_weights(T, fps, r, rows):
    """{level: (T,) weight} for a pose key's rows (see above), and the base weight (the leading bones')."""
    start, key = float(r.get("start", 0)), float(r.get("key", r.get("start", 0)))
    natural = min(1.0, max(0.0, float(r.get("natural", 0.5))))
    hold = range_weight(T, fps, 0.0, r.get("end", 0), r.get("fade", 0))     # 1 to the end (or easing out there)
    levels = sorted({key_level(n) for n in rows}) or [0]
    lo, n = levels[0], levels[-1] - levels[0]
    d = min(KEY_DELAY_MAX, 0.25 * natural * max(0.0, key - start) / n) if n else 0.0
    out = {}
    for lv in levels:
        k = lv - lo
        out[lv] = key_curve(T, fps, start + k * d, key - (n - k) * d, natural) * hold
    return out, out[levels[0]]


def uses_full(rt, job):
    """True when the Studio poses a bone beyond the 99 tracks (an item chain, the wings, the belly): the animation
    then gets rt.N_TRACKS_FULL tracks."""
    st = job.get("studio") or {}
    if not st.get("on"):
        return False
    high = set(rt.STUDIO_EXTRA_HIGH)
    dicts = list(st.get("actors") or []) + [a for r in (st.get("ranges") or []) for a in (r.get("actors") or [])]
    for d in dicts:
        for n, v in (d or {}).items():
            base = n[:-len(rt.SWAY_SUFFIX)] if n.endswith(rt.SWAY_SUFFIX) else n
            if base in high and isinstance(v, (list, tuple)) and any(float(c or 0) for c in v):
                return True
    return False


STUDIO_ACTORS = 6      # the Studio poses up to 6 people (request, 2026-12-07: "How else are we to do group hugs or
                        # anything like that? Limit to 6.")


def apply_studio(rt, names, parents, t, q, rest_t, rest_q, job, actor, ua, fps, log=None):
    """The Studio for one actor (0-5): whole clip, then every range. t, q changed in place."""
    st = job.get("studio") or {}
    if not st.get("on") or actor >= STUDIO_ACTORS:
        return
    whole = (st.get("actors") or [{}, {}])
    if actor < len(whole) and whole[actor]:
        for line in rt.studio_apply(names, parents, t, q, rest_t, rest_q, whole[actor], ua):
            log and log(f"studio, actor {actor + 1}: {line}")
        for line in rt.plant_feet(names, parents, t, q, rest_t, rest_q, whole[actor].get("plant") or []):
            log and log(f"studio, actor {actor + 1}: {line}")
        sw, w = sway_of(rt, whole[actor], len(t), fps)
        if sw:
            rt.studio_apply(names, parents, t, q, rest_t, rest_q, sw, ua, weight=w)
            log and log(f"studio, actor {actor + 1}: sway " + ", ".join(sw))
    for i, r in enumerate(ranges(job), start=1):
        offs = (r.get("actors") or [{}, {}])
        if actor < len(offs) and offs[actor] and r.get("key") is not None:      # a pose key
            rows = {n: v for n, v in offs[actor].items()
                    if n != "plant" and n != rt.SWAY_TIMING and not n.endswith(rt.SWAY_SUFFIX)}
            ws, w = key_weights(len(t), fps, r, rows)
            for lv in sorted(ws):
                grp = {n: v for n, v in rows.items() if key_level(n) == lv}
                if grp:
                    rt.studio_apply(names, parents, t, q, rest_t, rest_q, grp, ua, weight=ws[lv])
            log and log(f"studio, actor {actor + 1}, range {i}: pose key, moving {float(r.get('start', 0)):.2f}-"
                        f"{float(r['key']):.2f} s (natural {float(r.get('natural', 0.5)):.0%}): " + ", ".join(rows))
            for line in rt.plant_feet(names, parents, t, q, rest_t, rest_q, offs[actor].get("plant") or [], weight=w):
                log and log(f"studio, actor {actor + 1}, range {i}: {line}")
            sw, ws_ = sway_of(rt, offs[actor], len(t), fps, float(r.get("key", 0)), w)
            if sw:
                rt.studio_apply(names, parents, t, q, rest_t, rest_q, sw, ua, weight=ws_)
                log and log(f"studio, actor {actor + 1}, range {i}: sway " + ", ".join(sw))
        elif actor < len(offs) and offs[actor]:
            w = range_weight(len(t), fps, r.get("start", 0), r.get("end", 0), r.get("fade", 0))
            for line in (rt.studio_apply(names, parents, t, q, rest_t, rest_q, offs[actor], ua, weight=w)
                         + rt.plant_feet(names, parents, t, q, rest_t, rest_q, offs[actor].get("plant") or [],
                                         weight=w)):
                log and log(f"studio, actor {actor + 1}, range {i} ({r.get('start', 0):.1f}-{r.get('end', 0):.1f} s): "
                            f"{line}")
            sw, ws = sway_of(rt, offs[actor], len(t), fps, float(r.get("start", 0)), w)
            if sw:
                rt.studio_apply(names, parents, t, q, rest_t, rest_q, sw, ua, weight=ws)
                log and log(f"studio, actor {actor + 1}, range {i}: sway " + ", ".join(sw))
