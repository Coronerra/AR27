"""SMPL (FAB fab-video results) -> Skyrim XPMSSE animation (bones 0-98), Phase 1: in place, one person.

  python retarget.py <fab results.pkl> <skeleton.xml> <out_anim.xml> [--fps 30] [--preview out.mp4] [--video clip.mp4]

Method (per frame):
  W_j    SMPL joint world rotation from forward kinematics of smpl_pose_smoothed (camera frame).
  D_j  = C * P * W_j * M^T   the same rotation as a delta in Skyrim world axes:
         M: SMPL body axes -> Skyrim axes (SMPL +x left, +y up, +z front -> Skyrim -X, +Z, +Y)
         P: camera axes -> Skyrim world (camera x right, y down, z forward; the subject faces the camera)
         C: one clip-wide correction that levels the camera tilt and turns the mean facing to +Y.
  Q_b  = D_j * A_b * G_b      target world rotation of Skyrim bone b driven by SMPL joint j:
         G_b: the bone's world rest rotation (XPMSSE A-pose)
         A_b: minimal rotation turning the Skyrim rest bone direction onto the SMPL T-pose direction
              (bridges A-pose -> T-pose, so SMPL's rest = our rest)
  L_b  = Q_parent^T * Q_b     local rotation, with the real Skyrim parent (Spine hangs off COM, not Pelvis).
  Unmapped bones keep their rest local rotation. Forearm twist bones take a share of the wrist twist.
  COM translation: horizontal pinned; vertical so the lowest foot point stays at its rest height.
  Scale 1.0 everywhere; float tracks (weapon/shield/magic visibility) 1.0.
"""
import argparse
import json
import os
import pickle
import sys

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hkanim  # noqa: E402

N_TRACKS = 99
# All bones (request, 2026-12-05: "pick a bone, any bone that don't get animated using fab ... move those bones
# themselves manually and use the key frame generation alongside the fab generation"): bones 0-115 are the same in
# stock XPMSSE (126 bones), Anatomica (116) and GT (116), so an animation may drive all 116 (item chains, wings,
# belly) when the user poses one of bones 99-115; otherwise AR27 keeps writing 99 tracks as before.
N_TRACKS_FULL = 116
FAB_REPO = os.environ.get("FAB_REPO", r"D:\vid2hkx\FAB")

# Skyrim axes: X right, Y forward (character faces +Y), Z up.
M = np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float)   # SMPL body -> Skyrim
P = np.array([[-1, 0, 0], [0, 0, -1], [0, -1, 0]], float)  # camera -> Skyrim world (subject facing camera)

SMPL_PARENTS = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19, 20, 21]

# Skyrim bone -> (SMPL joint, Skyrim child for the rest direction, SMPL child for the T-pose direction)
# child None = no direction alignment (A = I): the bone keeps Skyrim's own rest shape and only receives the
# person's movement. Alignment is only for limbs, where the rests differ by *posture* (A-pose vs T-pose arms,
# leg stance). For the spine, neck, clavicles and feet the rests differ by *anatomy* (SMPL's spine curve and raised
# collarbones); aligning those pressed SMPL's shape onto Skyrim's: sway-back (neck bent 61° vs 3° at rest) and
# shrugged shoulders (+6-7 units). In-game run 3, 2026-11-28.
MAP = {
    "NPC COM [COM ]": (0, None, None),
    "NPC Pelvis [Pelv]": (0, None, None),
    "NPC L Thigh [LThg]": (1, "NPC L Calf [LClf]", 4),
    "NPC R Thigh [RThg]": (2, "NPC R Calf [RClf]", 5),
    "NPC L Calf [LClf]": (4, "NPC L Foot [Lft ]", 7),
    "NPC R Calf [RClf]": (5, "NPC R Foot [Rft ]", 8),
    "NPC L Foot [Lft ]": (7, None, None),
    "NPC R Foot [Rft ]": (8, None, None),
    "NPC Spine [Spn0]": (3, None, None),
    "NPC Spine1 [Spn1]": (6, None, None),
    "NPC Spine2 [Spn2]": (9, None, None),
    "NPC Neck [Neck]": (12, None, None),
    "NPC Head [Head]": (15, None, None),
    "NPC L Clavicle [LClv]": (13, None, None),
    "NPC R Clavicle [RClv]": (14, None, None),
    "NPC L UpperArm [LUar]": (16, "NPC L Forearm [LLar]", 18),
    "NPC R UpperArm [RUar]": (17, "NPC R Forearm [RLar]", 19),
    "NPC L Forearm [LLar]": (18, "NPC L Hand [LHnd]", 20),
    "NPC R Forearm [RLar]": (19, "NPC R Hand [RHnd]", 21),
    "NPC L Hand [LHnd]": (20, "NPC L Finger20 [LF20]", 22),
    "NPC R Hand [RHnd]": (21, "NPC R Finger20 [RF20]", 23),
}
TWIST = {  # twist bone -> (forearm, hand)
    "NPC L ForearmTwist1 [LLt1]": ("NPC L Forearm [LLar]", "NPC L Hand [LHnd]"),
    "NPC L ForearmTwist2 [LLt2]": ("NPC L Forearm [LLar]", "NPC L Hand [LHnd]"),
    "NPC R ForearmTwist1 [RLt1]": ("NPC R Forearm [RLar]", "NPC R Hand [RHnd]"),
    "NPC R ForearmTwist2 [RLt2]": ("NPC R Forearm [RLar]", "NPC R Hand [RHnd]"),
}
FEET = ["NPC L Foot [Lft ]", "NPC R Foot [Rft ]", "NPC L Toe0 [LToe]", "NPC R Toe0 [RToe]"]
# posture="creature" (the video shows the beast itself, e.g. a generated werewolf): these bones also take the video's
# own direction (bone -> child bone, SMPL child joint) instead of keeping the skeleton's built-in shape. With a human
# performer the werewolf keeps its hunch and stands on its toes; with a werewolf video that hunch was added twice
# (bent double in a crouch, tipped past flat lying down; request, 2026-12-04).
CREATURE_ALIGN = {
    "NPC Spine [Spn0]": ("NPC Spine1 [Spn1]", 6), "NPC Spine1 [Spn1]": ("NPC Spine2 [Spn2]", 9),
    "NPC Spine2 [Spn2]": ("NPC Neck [Neck]", 12), "NPC Neck [Neck]": ("NPC Head [Head]", 15),
    "NPC L Foot [Lft ]": ("NPC L Toe0 [LToe]", 10), "NPC R Foot [Rft ]": ("NPC R Toe0 [RToe]", 11),
}


# ---------------- inputs ----------------
HUMAN_SKELETON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reference", "skeleton",
                              "xpmse", "latest-hdt", "male", "skeleton.xml")
_CANON = None


def _stem(name):
    """'NPC L Clavicle [RClv]' -> 'npc l clavicle' (the part before the tag, which some skeletons get wrong)."""
    return name.split("[")[0].strip().lower()


def canonical_names(names):
    """Rename bones to the human XPMSSE names wherever the name stem matches (the werewolf skeleton tags its left
    arm '[RClv]', '[RUar]'...), so every bone lookup in this file works for any biped skeleton. Animation files
    bind tracks by order, not name, so the output is unaffected."""
    global _CANON
    if _CANON is None:
        try:
            _CANON = {_stem(n): n for n in hkanim.load_skeleton(HUMAN_SKELETON)[0][:N_TRACKS]}
        except Exception:  # noqa: BLE001
            _CANON = {}
    out, taken = [], set(names)
    for n in names:
        c = _CANON.get(_stem(n))
        if c and c != n and c not in taken:
            taken.add(c)
            out.append(c)
        else:
            out.append(n)
    return out


def load_skeleton_rest(path, full=False):
    """names, parents, rest translations, rest rotations. The human XPMSSE skeleton: its first 99 bones (what
    animations drive; full: the first N_TRACKS_FULL = 116, see there). Any other skeleton (werewolf, vampire lord, a
    custom race): every bone, names made canonical (canonical_names)."""
    import xml.etree.ElementTree as ET
    names, parents = hkanim.load_skeleton(path)
    root = ET.parse(path).getroot()
    sk = next(o for o in root.iter("hkobject") if o.get("class") == "hkaSkeleton")
    txt = next(p for p in sk.findall("hkparam") if p.get("name") == "referencePose").text
    rows = [ln.strip() for ln in txt.strip().splitlines() if ln.strip()]
    n = min(len(names), N_TRACKS_FULL if full else N_TRACKS) if "x_NPC LookNode [Look]" in names else len(names)
    t, q = [], []
    for ln in rows[:n]:
        parts = [list(map(float, g.split())) for g in ln.strip("()").split(")(")]
        t.append(parts[0])
        q.append(parts[1])
    return canonical_names(names[:n]), parents[:n], np.array(t), R.from_quat(np.array(q))


def extend_to_full(names, parents, out_t, out_q, skel_xml):
    """A human animation on 99 bones -> on N_TRACKS_FULL (116): bones 99-115 added in their rest pose (All bones,
    2026-12-05). Returns (names, parents, t, q); unchanged when it isn't the human skeleton or already has them."""
    names = list(names)
    if "x_NPC LookNode [Look]" not in names or len(names) >= N_TRACKS_FULL:
        return names, list(parents), out_t, out_q
    fn, fp, ft, fq = load_skeleton_rest(skel_xml, full=True)
    if len(fn) <= len(names) or list(fn[:len(names)]) != names:
        return names, list(parents), out_t, out_q
    T, B = out_t.shape[0], len(names)
    t = np.concatenate([out_t, np.repeat(np.asarray(ft[B:], float)[None], T, 0)], axis=1)
    q = list(out_q) + [R.from_quat(np.repeat(fq[b].as_quat()[None], T, 0)) for b in range(B, len(fn))]
    return list(fn), [int(p) for p in fp], t, q


def load_smpl_rest_joints():
    sys.path.insert(0, FAB_REPO)
    from bench.body_models import load_smpl_pkl
    smpl_dir = os.path.join(os.environ.get("FAB_HOME", os.path.expanduser("~/.cache/fab")), "body_models", "smpl")
    m = load_smpl_pkl(os.path.join(smpl_dir, "SMPL_NEUTRAL.pkl"))
    return np.asarray(m["J_regressor"] @ m["v_template"], float)  # (24, 3), T-pose, metres


H36M14_WRIST = {"R": 6, "L": 11}   # FAB joints2d_h36m14 (LSP order); verified against FAH's wrists (6-8 px)
# Settings below given "in frames" count VIDEO frames at REF_FPS: every clip they were tuned on was 24 fps. A clip at
# another rate uses the same time span (frames_at), so a 16 or 60 fps video gets the same cleanup as a 24 fps one
# (request, 2026-12-07: "what happens if a 120 fps video is input?").
REF_FPS = 24.0


def frames_at(n, fps):
    """n frames at REF_FPS -> the same time span in frames at fps (float)."""
    return float(n) * float(fps or REF_FPS) / REF_FPS


MERGE_GAP = 15                     # frames: a track that ends and a new one that starts nearby = same person
MIN_VISIBLE = 0.75                 # a person seen in less of the clip than this can't be converted (too much guessed)
SHORT_GAP = 6                      # frames: a missed detection this short is filled in, not "hidden" (tracker flicker)


def _iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / max(1e-9, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def people_in(frames, min_coverage=0.15, fps=REF_FPS):
    """Who is in the clip: one entry per person, sorted by first appearance.
    FAB's tracker (OC-SORT) gives each person a track id, but a person can get a new id after an occlusion. A track
    is merged into an earlier person when it starts at most MERGE_GAP frames after that person was last seen, near
    the same place (box IoU > 0.3, or centres within half a box height), and the two never appear together.
    A longer gap is merged too when the person vanished behind someone and comes back out from behind someone,
    near where they vanished (a hug: one dancer hidden behind the other for seconds).
    Each entry: id (the person's first track id: what a job stores as "person"), tracks, frames, coverage,
    first, last, main (coverage >= min_coverage), boxes {frame: [x0, y0, x1, y1]}, hidden (longest stretch, in
    frames, between their first and last appearance where they can't be seen) and hidden_at (its first frame),
    visible (share of the clip where they are seen or only missed for <= SHORT_GAP frames: what MIN_VISIBLE tests)."""
    T = len(frames)
    merge_gap, short_gap = frames_at(MERGE_GAP, fps), frames_at(SHORT_GAP, fps)
    tracks = {}
    for t, fr in enumerate(frames):
        for p in fr["people"]:
            tracks.setdefault(int(p.get("track", 0)), {})[t] = [float(v) for v in np.asarray(p["box"])[:4]]

    def behind_someone(box, t, own):     # box mostly covered by another track's box at frame t
        area = max(1e-9, (box[2] - box[0]) * (box[3] - box[1]))
        for k, bx in tracks.items():
            o = bx.get(t)
            if k in own or o is None:
                continue
            ix = max(0.0, min(box[2], o[2]) - max(box[0], o[0]))
            iy = max(0.0, min(box[3], o[3]) - max(box[1], o[1]))
            if ix * iy / area > 0.3:
                return True
        return False

    people = []
    for tid in sorted(tracks, key=lambda k: (min(tracks[k]), k)):
        boxes = tracks[tid]
        t0 = min(boxes)
        best, best_score = None, 0.0
        for g in people:
            if g["last"] >= t0:
                continue
            a, b = g["boxes"][g["last"]], boxes[t0]
            h = max(1.0, a[3] - a[1])
            dist = np.hypot((a[0] + a[2] - b[0] - b[2]) / 2, (a[1] + a[3] - b[1] - b[3]) / 2)
            if t0 - g["last"] <= merge_gap:
                score = max(_iou(a, b), 0.31 if dist < 0.5 * h else 0.0)
            elif (dist < h and behind_someone(a, g["last"], set(g["tracks"]))
                  and behind_someone(b, t0, {tid})):
                score = 0.301                    # hidden behind someone: weaker than a direct hand-over
            else:
                continue
            if score > 0.3 and score > best_score:
                best, best_score = g, score
        if best is None:
            people.append(dict(id=tid, tracks=[tid], boxes=dict(boxes), first=t0, last=max(boxes)))
        else:
            best["tracks"].append(tid)
            best["boxes"].update(boxes)
            best["last"] = max(best["last"], max(boxes))
    for g in people:
        g["frames"] = len(g["boxes"])
        g["coverage"] = g["frames"] / max(1, T)
        g["main"] = g["coverage"] >= min_coverage
        seen = sorted(g["boxes"])
        gaps = [(b - a - 1, a + 1) for a, b in zip(seen, seen[1:])] or [(0, seen[0])]
        g["hidden"], g["hidden_at"] = max(gaps)
        g["visible"] = (g["frames"] + sum(n for n, _ in gaps if n <= short_gap)) / max(1, T)
    return people


def hidden_note(p, fps):
    """Plain-language note for a person seen in less than MIN_VISIBLE of the clip ('' otherwise)."""
    vis = p.get("visible", p["coverage"])
    if vis >= MIN_VISIBLE:
        return ""
    why = ""
    if p.get("hidden", 0) > frames_at(MERGE_GAP, fps):
        a, T = p["hidden_at"], p["frames"] / max(1e-9, p["coverage"])
        why = (f": hidden (probably behind someone) for {(1 - vis) * T / fps:.1f} s of {T / fps:.1f} s, the "
               f"longest stretch {a / fps:.1f}-{(a + p['hidden']) / fps:.1f} s")
    return f"only visible in {vis:.0%} of the clip{why}"


FLIP_DEG = 90.0    # body facing jumps at least this far in one frame: no real turn does that (spins: <= 35/frame)
FLIP_BACK = 15     # frames: ...and comes back within this long = the tracker turned the person round for a moment


def facing_flips(dets, times, fps=REF_FPS):
    """Indices of detections where the tracker turned the person round for a moment: the body facing (SMPL root)
    jumps by FLIP_DEG or more from the last good frame and comes back within FLIP_BACK frames. Common when people
    are filmed side-on, where front and back look alike. A real spin turns gradually, so it never matches."""
    if len(dets) < 3:
        return []
    rot = R.from_rotvec([np.asarray(p["smpl_pose"]).reshape(-1, 3)[0] for p in dets])   # raw: smoothing smears

    def deg(i, k):
        return np.degrees((rot[i] * rot[k].inv()).magnitude())

    turn = 35.0 * REF_FPS / float(fps or REF_FPS)      # 35 deg per frame at 24 fps (840 deg/s) of real turning
    back_within = frames_at(FLIP_BACK, fps)

    def far(i, ref):     # allow that much real turning across a detection gap
        return deg(i, ref) >= FLIP_DEG + turn * max(0, times[i] - times[ref] - 1)

    out, ref, i = [], 0, 1
    while i < len(dets):
        if not far(i, ref):
            ref, i = i, i + 1
            continue
        back = next((j for j in range(i + 1, len(dets)) if times[j] - times[i] <= back_within
                     and deg(j, i) >= FLIP_DEG and deg(j, ref) < FLIP_DEG), None)   # jumps back again
        if back is None:             # never comes back: take it as real
            ref, i = i, i + 1
            continue
        out.extend(range(max(1, i - 1), min(len(dets) - 1, back + 1)))   # +1 frame each side (smoothed poses)
        ref, i = back, back + 1
    return sorted(set(out))


def repeated_frames_of(body_pkl):
    """Frames the video only repeats (repeats.json, written by the converter's prepare step next to body.pkl)."""
    p = os.path.join(os.path.dirname(os.path.abspath(body_pkl)), "repeats.json")
    try:
        with open(p, encoding="utf-8") as f:
            return [int(t) for t in json.load(f).get("repeats", [])]
    except (OSError, ValueError):
        return []


def load_fab(path, person=None, min_visible=None):
    """FAB results -> per-frame SMPL pose, fps, contacts, camera translation, and meta.
    person=None: the lowest track id in each frame (single-person clips; unchanged behaviour). person=<id>: that
    person (see people_in), with short gaps held from the nearest frame where they are visible.
    meta: wrists2d {"R"/"L": (T, 2) image px} and box_h (T,) of the chosen person (to pick their FAH hands),
    person, coverage, held (frames filled because the person wasn't detected), seen (T,) bool (a real, unflipped
    detection), joints2d (T, 14, 2) and vis14 (T, 14) (FAB's P(visible) of the 14 joints, LSP order).
    min_visible: override MIN_VISIBLE (the second-angle merge accepts people that one view barely sees)."""
    with open(path, "rb") as f:
        r = pickle.load(f)
    frames = r["frames"]
    T = len(frames)
    chosen = [None] * T
    seen = list(range(T))
    meta = dict(person=person, coverage=1.0, held=0)
    if person is None:
        for t, fr in enumerate(frames):
            if not fr["people"]:
                raise ValueError("Nobody was tracked in some frames of this clip (the person detector didn't find anyone). "
                                 "Trim the clip to where the person is in view.")
            chosen[t] = min(fr["people"], key=lambda q: q.get("track", 0))
    else:
        people = people_in(frames, fps=float(r["fps"]))
        g = next((p for p in people if int(person) in p["tracks"]), None)
        if g is None:
            found = ", ".join(f"{p['id']} ({p['coverage']:.0%})" for p in people if p["main"]) or "none"
            raise ValueError(f"person {person} is not in this clip's tracking (people found: {found})")
        want = set(g["tracks"])
        for t, fr in enumerate(frames):
            mine = [p for p in fr["people"] if int(p.get("track", 0)) in want]
            if mine:
                chosen[t] = max(mine, key=lambda q: q.get("det_score", 0.0))
        seen = [t for t in range(T) if chosen[t] is not None]
        flips = facing_flips([chosen[t] for t in seen], seen, float(r["fps"]))
        for i in flips:                                  # front/back confusion (side-on views): fill in instead
            chosen[seen[i]] = None
        seen = [t for t in range(T) if chosen[t] is not None]
        meta["flips"] = len(flips)
        meta.update(coverage=len(seen) / T, held=T - len(seen))
        if g["visible"] < (MIN_VISIBLE if min_visible is None else min_visible):
            raise ValueError(f"person {person} is {hidden_note(g, r['fps'])}. The converter needs to see a person in "
                             f"at least {MIN_VISIBLE:.0%} of the clip, or it would have to invent their moves. Use a "
                             f"clip (or a camera angle) where they stay in view, or trim to where they are visible "
                             f"(frames {g['first']}-{g['last']} at {r['fps']:.0f} fps)")
        for t in range(T):                               # hold the nearest visible frame across gaps
            if chosen[t] is None:
                chosen[t] = chosen[min(seen, key=lambda s: (abs(s - t), s))]
    rep = repeated_frames_of(path)
    if rep:                    # the video repeats frames (e.g. 16 fps saved as 24): fill them in from the real ones,
        rs = set(rep)          # so the motion flows instead of stepping
        keep = [t for t in seen if t not in rs]
        if len(keep) > 1:
            seen = keep
        meta["repeats"] = len(rep)
    poses, contacts, cam_t, box_h, j2s, vis = [], [], [], [], [], []
    wr = {"R": [], "L": []}
    for p in chosen:
        poses.append(p.get("smpl_pose_smoothed", p["smpl_pose"]))
        contacts.append(p.get("contact_video", p.get("contact", np.zeros(16))))
        cam_t.append(p.get("cam_t_smoothed", p.get("cam_t", np.zeros(3))))
        b = np.asarray(p["box"], float)
        box_h.append(b[3] - b[1])
        j2 = np.asarray(p.get("joints2d_h36m14", np.full((14, 2), np.nan)), float)
        for s, i in H36M14_WRIST.items():
            wr[s].append(j2[i])
        j2s.append(j2)
        kv = p.get("keypoint_visibility")
        vis.append(np.asarray(kv, float)[70:84, 0] if kv is not None else np.ones(14))
    poses = np.array(poses, float).reshape(-1, 24, 3)
    cam_t, box_h = np.array(cam_t, float), np.array(box_h, float)
    wr = {s: np.array(v, float) for s, v in wr.items()}
    if 1 < len(seen) < T:      # missed frames between two seen ones: blend instead of a frozen copy, so a tracker
        sa = np.array(seen)    # that drops someone every other frame doesn't make them stutter
        inner = np.setdiff1d(np.arange(sa[0], sa[-1] + 1), sa)
        if len(inner):
            for j in range(24):
                poses[inner, j] = Slerp(sa, R.from_rotvec(poses[sa, j]))(inner).as_rotvec()
            for k in range(3):
                cam_t[inner, k] = np.interp(inner, sa, cam_t[sa, k])
            box_h[inner] = np.interp(inner, sa, box_h[sa])
            for s in wr:
                for k in range(2):
                    wr[s][inner, k] = np.interp(inner, sa, wr[s][sa, k])
    seen_mask = np.zeros(T, bool)
    seen_mask[np.asarray(seen, int)] = True
    meta.update(wrists2d=wr, box_h=box_h, seen=seen_mask, joints2d=np.array(j2s, float), vis14=np.array(vis, float))
    return poses, float(r["fps"]), np.array(contacts), cam_t, meta


UNITS_PER_M = 69.99  # Skyrim: 1 unit = 1.4288 cm


# FAB contact channels (docs/contact.md): 8 static then 8 any; regions l_heel, l_toe, r_heel, r_toe, ...
FOOT_FLAT = {"NPC L Foot [Lft ]": (7, 0, 1), "NPC R Foot [Rft ]": (8, 2, 3)}  # bone: (SMPL ankle, heel, toe)


# ---------------- math ----------------
def fk_rot(local):  # local: list of 24 Rotation stacks (T,) -> world rotations
    world = [None] * 24
    for j in range(24):
        world[j] = local[j] if SMPL_PARENTS[j] < 0 else world[SMPL_PARENTS[j]] * local[j]
    return world


def min_rot(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(np.dot(a, b))
    s = np.linalg.norm(v)
    if s < 1e-9:
        return R.identity() if c > 0 else R.from_rotvec(np.pi * _perp(a))
    return R.from_rotvec(v / s * np.arctan2(s, c))


def _perp(a):
    p = np.cross(a, [1, 0, 0])
    if np.linalg.norm(p) < 1e-6:
        p = np.cross(a, [0, 1, 0])
    return p / np.linalg.norm(p)


def fk_world(names, parents, loc_t, loc_q):
    """Per frame world positions/rotations. loc_t (F,B,3), loc_q list of B Rotation stacks (F,)."""
    F, B = loc_t.shape[:2]
    wp = np.zeros((F, B, 3))
    wq = [None] * B
    for b in range(B):
        pb = parents[b]
        if pb < 0:
            wq[b], wp[:, b] = loc_q[b], loc_t[:, b]
        else:
            wq[b] = wq[pb] * loc_q[b]
            wp[:, b] = wp[:, pb] + wq[pb].apply(loc_t[:, b])
    return wp, wq


def swing_twist_angle(rot, axis):
    """Twist angle (rad) of rotations `rot` about unit `axis` (in the same frame)."""
    q = rot.as_quat()  # x y z w
    q = q * np.where(q[:, 3:4] < 0, -1.0, 1.0)        # w >= 0, so the angle stays in [-180, 180] deg
    proj = q[:, :3] @ axis
    return 2 * np.arctan2(proj, q[:, 3])


# ---------------- main ----------------
def planted_mask(p, on=0.6, off=0.4):
    """Hysteresis on a contact probability track -> bool per frame."""
    m = np.zeros(len(p), bool)
    state = False
    for i, v in enumerate(p):
        state = v > on if not state else v > off
        m[i] = state
    return m


def foot_lock_offsets(wp, contact, idx, smooth_sigma=1.5, fps=REF_FPS):
    """Horizontal COM offset per frame that keeps planted feet where they landed.
    Each foot gets an anchor when it becomes planted (its position at that frame, with the offset so far);
    while planted it pulls the body so that it stays on its anchor; contact-weighted mean over planted feet.
    No foot planted: hold the last offset. A light Gaussian smooth removes contact-edge steps."""
    T = wp.shape[0]
    smooth_sigma = frames_at(smooth_sigma, fps)        # sigma: frames at 24 fps
    masks = {bn: planted_mask(np.minimum(contact[:, h], contact[:, t])) for bn, (_, h, t) in FOOT_FLAT.items()}
    weights = {bn: np.minimum(contact[:, h], contact[:, t]) for bn, (_, h, t) in FOOT_FLAT.items()}
    off = np.zeros((T, 2))
    anchor = {}
    cur = np.zeros(2)
    for f in range(T):
        num, den = np.zeros(2), 0.0
        for bn in FOOT_FLAT:
            p = wp[f, idx[bn], :2]
            if masks[bn][f]:
                if bn in anchor:
                    w = max(weights[bn][f], 1e-3)
                    num += w * (anchor[bn] - p)
                    den += w
            else:
                anchor.pop(bn, None)
        if den > 0:
            cur = num / den
        for bn in FOOT_FLAT:  # new anchors are placed after this frame's offset is known
            if masks[bn][f] and bn not in anchor:
                anchor[bn] = wp[f, idx[bn], :2] + cur
        off[f] = cur
    if smooth_sigma > 0:
        r = int(3 * smooth_sigma)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / smooth_sigma) ** 2)
        k /= k.sum()
        pad = np.pad(off, ((r, r), (0, 0)), mode="edge")
        off = np.stack([np.convolve(pad[:, i], k, mode="valid") for i in range(2)], 1)
    return off


# seated people keep their seat (request, 2026-12-05: a couple sits still on the grass, but when she leans her head on his
# shoulder the tracker's distance to her changes and her whole body slid 25-30 cm back). In a scene each person's
# place comes from FAB's camera translation; while someone sits on the ground, the lower body (pelvis, legs, feet)
# is held on one spot (the median of that sitting stretch); the upper body still moves as tracked.
SEAT_BASE = ("NPC Pelvis [Pelv]", "NPC L Thigh [LThg]", "NPC R Thigh [RThg]", "NPC L Calf [LClf]",
             "NPC R Calf [RClf]", "NPC L Foot [Lft ]", "NPC R Foot [Rft ]")
SEAT_ON, SEAT_OFF = 0.35, 0.45     # pelvis height / standing pelvis height: below ON = seated, above OFF = up again


def seat_hold(wp, idx, rest_wp, fps, fade=0.4, min_len=0.5, smooth_sigma=2.0):
    """(T, 2) horizontal COM correction that keeps a seated person's lower body on one spot, and the number of
    seated frames. wp: world positions with the ground snap applied. A sitting stretch shorter than min_len seconds
    is left alone; the hold fades in / out over `fade` seconds where the person sits down or gets up (not at the
    clip's own start / end)."""
    T = len(wp)
    pel = idx.get("NPC Pelvis [Pelv]")
    base_ids = [idx[n] for n in SEAT_BASE if n in idx]
    if pel is None or T < 2:
        return np.zeros((T, 2)), 0
    floor = min(rest_wp[idx[f], 2] for f in FEET if f in idx)
    stand = max(1e-6, rest_wp[pel, 2] - floor)
    ratio = (wp[:, pel, 2] - floor) / stand
    smooth_sigma = frames_at(smooth_sigma, fps)        # sigma: frames at 24 fps
    seated = planted_mask(1.0 - ratio, on=1.0 - SEAT_ON, off=1.0 - SEAT_OFF)
    base = wp[:, base_ids, :2].mean(1)
    corr, w = np.zeros((T, 2)), np.zeros(T)
    nf = max(1, int(round(fade * fps)))
    f = 0
    while f < T:
        if not seated[f]:
            f += 1
            continue
        a = f
        while f < T and seated[f]:
            f += 1
        b = f
        if b - a < min_len * fps:
            continue
        corr[a:b] = np.median(base[a:b], 0) - base[a:b]
        ww = np.ones(b - a)
        if a > 0:
            ww = np.minimum(ww, np.arange(1, b - a + 1) / nf)
        if b < T:
            ww = np.minimum(ww, np.arange(b - a, 0, -1) / nf)
        w[a:b] = np.clip(ww, 0, 1)
    out = corr * w[:, None]
    if smooth_sigma > 0 and out.any():
        r = int(3 * smooth_sigma)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / smooth_sigma) ** 2)
        k /= k.sum()
        pad = np.pad(out, ((r, r), (0, 0)), mode="edge")
        out = np.stack([np.convolve(pad[:, i], k, mode="valid") for i in range(2)], 1)
    return out, int((w > 0).sum())


def airborne_lift(dz_snap, cam_t, contact, cam_to_world, max_lift=60.0, fps=REF_FPS):
    """Extra COM height when no foot is planted (jumps), else 0.
    e(t) = FAB's root height (camera translation -> Skyrim world, in units) minus the feet-on-floor height.
    On grounded frames e is just a bias (camera height, depth error); interpolate that baseline across the
    airborne gap, and lift by how far e rises above it. Weighted by an airborne factor from the static foot
    contacts, so the lift fades in and out instead of popping."""
    T = len(dz_snap)
    h = cam_to_world.apply(cam_t)[:, 2] * UNITS_PER_M
    e = h - dz_snap
    planted = np.minimum(contact[:, [0, 2]], contact[:, [1, 3]]).max(1)   # best foot: min(heel, toe) static
    grounded = planted >= 0.5
    if grounded.sum() < 2 or grounded.all():
        return np.zeros(T), np.zeros(T)
    t = np.arange(T)
    base = np.interp(t, t[grounded], e[grounded])
    w = np.clip((0.5 - planted) / 0.3, 0, 1)
    sg = frames_at(1.5, fps)                          # sigma 1.5 frames at 24 fps
    rk = max(1, int(round(4 * sg / 1.5)))
    k = np.exp(-0.5 * (np.arange(-rk, rk + 1) / sg) ** 2)
    k /= k.sum()
    w = np.convolve(np.pad(w, rk, mode="edge"), k, mode="valid")
    lift = np.clip(e - base, 0, max_lift) * w
    return lift, w


CLAVICLES = {"R": ("NPC R Clavicle [RClv]", "NPC R UpperArm [RUar]", "NPC R Forearm [RLar]"),
             "L": ("NPC L Clavicle [LClv]", "NPC L UpperArm [LUar]", "NPC L Forearm [LLar]")}


BODY_PRESETS = {
    # floor: the resting shoulder (UpperArm joint) may not sit lower than Skyrim's rest height + floor (units, along
    # the torso's up), so the clavicle never sags below the body's sculpted line (in-game run 6: sloped, stretched
    # traps). ratio: clavicle lift per degree of arm elevation past 30 deg.
    "male": dict(floor=1.0, ratio=0.35),     # Skyrim male bodies are sculpted with heavy traps/deltoids
    "female": dict(floor=-1.0, ratio=0.30),  # softer, slightly lower shoulder line
}


def shoulder_rhythm(names, parents, rest_t, rest_q, idx, loc_q, start=30.0, ratio=0.3, cap=35.0, floor=None):
    """Scapulohumeral rhythm: raising an arm past `start` degrees also lifts the clavicle, `ratio` degrees per degree
    of extra arm elevation, up to `cap`. SMPL barely models this, so with Skyrim's rest clavicles a raised arm came
    out of a sunken shoulder (in-game run 4). The upper arm keeps its world rotation, so the tracked arm direction
    is unchanged; only the shoulder joint rises. Returns per-side (max elevation, max lift) in degrees."""
    T = len(loc_q[0])
    _, wq = fk_world(names, parents, np.zeros((T, len(names), 3)), loc_q)
    rp, rq = fk_world(names, parents, rest_t[None], [rest_q[b:b + 1] for b in range(len(names))])
    sp2 = idx["NPC Spine2 [Spn2]"]
    up = (wq[sp2] * rq[sp2][0].inv()).apply(np.array([0, 0, 1.0]))          # torso up in the current pose
    report = {}
    for side, (cl, ua, fa) in CLAVICLES.items():
        c, u = idx[cl], idx[ua]
        arm = wq[u].apply(np.repeat((rest_t[idx[fa]] / np.linalg.norm(rest_t[idx[fa]]))[None], T, 0))
        elev = np.degrees(np.arccos(np.clip((arm * -up).sum(1), -1, 1)))     # 0 = hanging, 90 = out, 180 = up
        lift = np.clip((elev - start) * ratio, 0, cap)
        clen = np.linalg.norm(rest_t[u])
        cdir = wq[c].apply(np.repeat((rest_t[u] / clen)[None], T, 0))           # clavicle -> shoulder
        axis = np.cross(cdir, up)
        axis /= np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-9)
        if floor is not None:
            # resting floor: clavicle elevation (angle of clavicle->shoulder above the torso's horizontal) at least
            # the rest elevation + asin(floor / clavicle length)
            rest_dir = rq[c][0].apply(rest_t[u] / clen)
            rest_up = rq[sp2][0].apply(rq[sp2][0].inv().apply(np.array([0, 0, 1.0])))
            e_rest = np.degrees(np.arcsin(np.clip(rest_dir @ rest_up, -1, 1)))
            e_floor = e_rest + np.degrees(np.arcsin(np.clip(floor / clen, -1, 1)))
            e_cur = np.degrees(np.arcsin(np.clip((cdir * up).sum(1), -1, 1)))
            lift = np.maximum(lift, e_floor - e_cur)                           # whichever lifts more
        new_c = R.from_rotvec(axis * np.radians(lift)[:, None]) * wq[c]       # tilt the lateral end toward "up"
        loc_q[c] = wq[parents[c]].inv() * new_c
        loc_q[u] = new_c.inv() * wq[u]                                         # arm keeps its world rotation
        report[side] = (float(elev.max()), float(lift.max()))
    return report


UPPERARM_TWIST = {  # (upper arm, twist1 at the shoulder, twist2 ~31% down the arm, forearm)
    "R": ("NPC R UpperArm [RUar]", "NPC R UpperarmTwist1 [RUt1]", "NPC R UpperarmTwist2 [RUt2]", "NPC R Forearm [RLar]"),
    "L": ("NPC L UpperArm [LUar]", "NPC L UpperarmTwist1 [LUt1]", "NPC L UpperarmTwist2 [LUt2]", "NPC L Forearm [LLar]"),
}


def upperarm_twist(rest_t, rest_q, idx, loc_q, shoulder_cancel=0.5):
    """Share the upper arm's own twist along its twist bones so the skin between deltoid and bicep doesn't fold
    (in-game run 6: a 'pop' there). Skin at the shoulder counter-rotates `shoulder_cancel` of the twist, fading
    linearly to 0 at the elbow; each twist bone gets the counter-twist for its position along the arm."""
    report = {}
    for side, (ua, t1, t2, fa) in UPPERARM_TWIST.items():
        u = idx[ua]
        arm_len = np.linalg.norm(rest_t[idx[fa]])
        ax_ua = rest_t[idx[fa]] / arm_len                                 # arm axis in the upper arm's frame
        delta = rest_q[u].inv() * loc_q[u]                                # upper arm rotation relative to rest
        theta = swing_twist_angle(delta, ax_ua)
        T = len(theta)
        f1 = 0.0                                                          # twist1 sits at the shoulder
        f2 = float(np.clip(np.linalg.norm(rest_t[idx[t2]]) / arm_len, 0, 1))
        net1 = -shoulder_cancel * (1 - f1) * theta
        net2 = -shoulder_cancel * (1 - f2) * theta
        ax_t1 = rest_q[idx[t1]].inv().apply(ax_ua)                        # arm axis in twist1's frame
        loc_q[idx[t1]] = R.from_quat(np.repeat(rest_q[idx[t1]].as_quat()[None], T, 0)) * R.from_rotvec(np.outer(net1, ax_t1))
        ax_t2 = rest_t[idx[t2]] / max(np.linalg.norm(rest_t[idx[t2]]), 1e-9)   # twist2 offset runs along the arm
        ax_t2 = rest_q[idx[t2]].inv().apply(ax_t2)
        loc_q[idx[t2]] = R.from_quat(np.repeat(rest_q[idx[t2]].as_quat()[None], T, 0)) * R.from_rotvec(np.outer(net2 - net1, ax_t2))
        report[side] = f"upper arm twist max {np.degrees(np.abs(theta)).max():.0f} deg; twist2 at {f2:.2f} of the arm"
    return report


ARMS = {"R": ("NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]", 21),
        "L": ("NPC L UpperArm [LUar]", "NPC L Forearm [LLar]", "NPC L Hand [LHnd]", 20)}


def smpl_positions(W, Js):
    """SMPL joint positions per frame (metres, SMPL rest frame rotated by the world rotations W)."""
    T = len(W[0])
    Pp = np.zeros((T, 24, 3))
    for j in range(1, 24):
        pj = SMPL_PARENTS[j]
        Pp[:, j] = Pp[:, pj] + W[pj].apply(Js[j] - Js[pj])
    return Pp


def two_bone_ik(S, E, H, Tg):
    """Per frame: new elbow position for shoulder S, elbow E, wrist H reaching target Tg (all (T,3)).
    The elbow stays in the plane of (S, E, Tg), on its current side."""
    a = np.linalg.norm(E - S, axis=1)
    b = np.linalg.norm(H - E, axis=1)
    d_vec = Tg - S
    d = np.clip(np.linalg.norm(d_vec, axis=1), np.abs(a - b) + 1e-3, a + b - 1e-3)
    u = d_vec / np.maximum(np.linalg.norm(d_vec, axis=1, keepdims=True), 1e-9)
    side = (E - S) - ((E - S) * u).sum(1, keepdims=True) * u          # current elbow offset off the S->Tg line
    n = np.linalg.norm(side, axis=1, keepdims=True)
    v = np.where(n > 1e-6, side / np.maximum(n, 1e-9), _any_perp(u))
    cosA = np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1)
    sinA = np.sqrt(1 - cosA * cosA)
    return S + a[:, None] * (cosA[:, None] * u + sinA[:, None] * v), S + d[:, None] * u


def _any_perp(u):
    p = np.cross(u, np.array([0, 0, 1.0]))
    bad = np.linalg.norm(p, axis=1) < 1e-6
    p[bad] = np.cross(u[bad], np.array([1.0, 0, 0]))
    return p / np.linalg.norm(p, axis=1, keepdims=True)


def min_rot_batch(a, b):
    a = a / np.linalg.norm(a, axis=1, keepdims=True)
    b = b / np.linalg.norm(b, axis=1, keepdims=True)
    v = np.cross(a, b)
    s = np.linalg.norm(v, axis=1)
    ang = np.arctan2(s, (a * b).sum(1))
    axis = np.where(s[:, None] > 1e-9, v / np.maximum(s[:, None], 1e-12), 0.0)
    return R.from_rotvec(axis * ang[:, None])


def hand_head_ik(names, parents, loc_t, loc_q, idx, Pp, smpl_to_world, k, near=22.0, far=34.0):
    """Contact IK: when the person's wrist is near their head, place the Skyrim hand at the same offset from the
    Skyrim head (SMPL offset turned into Skyrim world axes and scaled by body height k), by bending the shoulder
    and elbow. Weight 1 below `near` units, 0 above `far` (smoothstep), so free arm motion is untouched.
    The hand keeps its world orientation. Returns per-side weights for reporting."""
    wp, wq = fk_world(names, parents, loc_t, loc_q)
    head = idx["NPC Head [Head]"]
    report = {}
    for side, (ua, fa, hd, jw) in ARMS.items():
        off = smpl_to_world.apply(Pp[:, jw] - Pp[:, 15]) * k
        dist = np.linalg.norm(off, axis=1)
        s = np.clip((far - dist) / (far - near), 0, 1)
        w = s * s * (3 - 2 * s)
        if w.max() <= 0:
            report[side] = (0.0, 0)
            continue
        H = wp[:, idx[hd]]
        arm_to(parents, loc_q, idx, wp, wq, side, H + w[:, None] * (wp[:, head] + off - H))
        report[side] = (float(w.max()), int((w > 0.5).sum()))
    return report


HAND_FLOOR_EASE = 8.0      # frames (sigma) over which hand_floor's bend comes and goes


def hand_floor(names, parents, loc_t, loc_q, idx, floor=None, fps=REF_FPS):
    """Hands (with their fingers) that would go through the floor are bent up onto it (two-bone arm IK; the hand keeps
    its turn). Arms don't hold the body up: a werewolf's long arms went 36-63 units under the floor while its
    performer knelt with hands near the ground, and lifting the whole body for them made it float (request,
    2026-12-04). Returns {side: (frames moved, max cm)}."""
    floor = BODY_FLOOR if floor is None else floor
    wp, wq = fk_world(names, parents, loc_t, loc_q)
    report = {}
    for side, (ua, fa, hd, _jw) in ARMS.items():
        if hd not in idx:
            continue
        h = idx[hd]
        sub = [i for i in range(len(names)) if i == h or _descends(parents, i, h)]
        low = wp[:, sub, 2].min(1)
        # eased in and out: the widest need over +-4 frames, then smoothed (a fist punched into the ground needed
        # 96 cm within a few frames; switched on that fast, the forearm stepped 43 deg in one frame; request, 2026-12-04)
        raw = np.maximum(0.0, floor - low)
        w = max(1, int(round(frames_at(4, fps))))
        wide = np.max([np.roll(np.pad(raw, w, mode="edge"), k)[w:-w] for k in range(-w, w + 1)], 0)
        need = _gauss(wide, frames_at(HAND_FLOOR_EASE, fps))
        need = np.where(need > 0.05, need, 0.0)
        if need.max() <= 0:
            continue
        Tg = wp[:, h].copy()
        Tg[:, 2] += need
        # the hand turns with the forearm: held still in the world while the forearm swung up to 96 cm, the wrist
        # twisted past 180 deg and the forearm twist bones flipped 88 deg in one frame (request, 2026-12-04)
        arm_to(parents, loc_q, idx, wp, wq, side, Tg, hand_world=False)
        report[side] = (int((need > 0).sum()), float(need.max() * CM_PER_UNIT))
    return report


def _descends(parents, i, anc):
    while i >= 0:
        i = int(parents[i])
        if i == anc:
            return True
    return False


def arm_to(parents, loc_q, idx, wp, wq, side, Tg, hand_world=True):
    """Bend the shoulder and elbow so the hand reaches Tg (T,3); the hand keeps its world orientation (hand_world;
    False: it keeps its turn relative to the forearm).
    wp/wq: world positions/rotations before the change (the other arm is not affected)."""
    ua, fa, hd, _ = ARMS[side]
    S, E, H = wp[:, idx[ua]], wp[:, idx[fa]], wp[:, idx[hd]]
    E2, H2 = two_bone_ik(S, E, H, Tg)
    r1 = min_rot_batch(E - S, E2 - S)                       # swing the upper arm
    q_ua = r1 * wq[idx[ua]]
    h_after = E2 + r1.apply(H - E)
    r2 = min_rot_batch(h_after - E2, H2 - E2)               # then the forearm
    q_fa = r2 * r1 * wq[idx[fa]]
    loc_q[idx[ua]] = wq[parents[idx[ua]]].inv() * q_ua
    loc_q[idx[fa]] = q_ua.inv() * q_fa
    if hand_world:                                          # else the hand turns with the forearm
        loc_q[idx[hd]] = q_fa.inv() * wq[idx[hd]]


def forearm_twist(rest_t, rest_q, idx, loc_q):
    """Forearm twist bones take their share of the hand's twist about the forearm axis, by position along it."""
    report = {}
    for tb, (fa, hd) in TWIST.items():
        T = len(loc_q[idx[hd]])
        axis = rest_t[idx[hd]] / np.linalg.norm(rest_t[idx[hd]])           # hand offset in forearm space
        ang = swing_twist_angle(loc_q[idx[hd]], axis)
        frac = float(np.clip(np.dot(rest_t[idx[tb]], axis) / np.linalg.norm(rest_t[idx[hd]]), 0, 1))
        rest_tw = R.from_quat(np.repeat(rest_q[idx[tb]].as_quat()[None], T, 0))
        loc_q[idx[tb]] = R.from_rotvec(np.outer(ang * frac, axis)) * rest_tw
        report[tb] = frac
    return report


# ---------------- fingers from FAH (21 joints per hand: wrist, then 4 per finger thumb..pinky) ----------------
FINGER_NAMES = {"R": [f"NPC R Finger{f}{k} [RF{f}{k}]" for f in range(5) for k in range(3)],
                "L": [f"NPC L Finger{f}{k} [LF{f}{k}]" for f in range(5) for k in range(3)]}


def _palm_frame(wrist, index_base, middle_base, pinky_base):
    """Orthonormal palm frame (..., 3, 3) columns: x = toward the middle finger, y = pinky -> index, z = x × y."""
    x = middle_base - wrist
    x = x / np.linalg.norm(x, axis=-1, keepdims=True)
    y = index_base - pinky_base
    y = y - (y * x).sum(-1, keepdims=True) * x
    y = y / np.linalg.norm(y, axis=-1, keepdims=True)
    return np.stack([x, y, np.cross(x, y)], -1)


FAH_MIN_RUN = 4         # a hand must be seen this many frames in a row to count (shorter glimpses are guesses)
FAH_OUTLIER_DEG = 60.0  # a seen frame whose finger directions stray this far from its neighbours' median is dropped
HAND_MATCH = 0.15   # a FAH hand belongs to the chosen person if its wrist is within 15% of their box height


def load_fah_fingers(path, T, owner=None, fps=REF_FPS):
    """Per side: (T, 5, 3, 3) finger segment directions in FAH palm coordinates, and a (T,) seen mask.
    Gaps are filled by linear interpolation between seen frames (nearest at the ends), then a light smooth.
    owner=None: the highest-scoring hand per side (single-person clips). owner=load_fab meta: the hand of that side
    whose wrist is nearest the chosen person's wrist (within HAND_MATCH x box height), so in a two-person clip the
    fingers come from the right person."""
    with open(path, "rb") as f:
        r = pickle.load(f)
    frames = r["frames"]
    if len(frames) != T:
        raise ValueError(f"FAH has {len(frames)} frames, FAB has {T}: run both on the same clip")
    out = {}
    for side, want_right in (("R", True), ("L", False)):
        d = np.full((T, 5, 3, 3), np.nan)
        palms = np.full((T, 3, 3), np.nan)                           # palm frame in camera coordinates
        for t, fr in enumerate(frames):
            hands = [h for h in fr["pred"] if bool(h.get("is_right")) == want_right and not h.get("filled")]
            if owner is not None and hands:
                w, lim = owner["wrists2d"][side][t], HAND_MATCH * owner["box_h"][t]
                dist = [np.linalg.norm(np.asarray(h["joints2d"], float)[0] - w) for h in hands]
                hands = [hands[int(np.argmin(dist))]] if np.isfinite(w).all() and min(dist) < lim else []
            if not hands:
                continue
            j = np.asarray(max(hands, key=lambda h: h.get("score", 0))["joints3d"], float)
            F = _palm_frame(j[0], j[5], j[9], j[17])
            palms[t] = F
            for fi in range(5):
                c = j[1 + 4 * fi: 5 + 4 * fi]                         # knuckle, two middle joints, tip
                seg = c[1:] - c[:-1]
                seg = seg / np.linalg.norm(seg, axis=-1, keepdims=True)
                d[t, fi] = seg @ F                                   # camera -> palm coordinates
        seen = ~np.isnan(d[:, 0, 0, 0])
        # unreliable glimpses (couple test 2026-11-29: a hand hidden behind the partner was "seen" for 2-3 frames
        # as a curled finger -> 65 deg/frame flip): drop seen runs shorter than FAH_MIN_RUN frames, then frames whose
        # finger directions stray > FAH_OUTLIER_DEG from the median of their seen neighbours
        t = 0
        while t < T:
            if seen[t]:
                e = t
                while e < T and seen[e]:
                    e += 1
                if e - t < max(1, round(frames_at(FAH_MIN_RUN, fps))):
                    seen[t:e] = False
                t = e
            else:
                t += 1
        si = np.where(seen)[0]
        bad = []
        for n, t in enumerate(si):
            nb = si[max(0, n - 3): n + 4]
            med = np.median(d[nb], axis=0)
            med /= np.linalg.norm(med, axis=-1, keepdims=True)
            dev = np.degrees(np.arccos(np.clip((d[t] * med).sum(-1), -1, 1)))
            if dev.max() > FAH_OUTLIER_DEG:
                bad.append(t)
        seen[bad] = False
        rep = [t for t in repeated_frames_of(path) if t < T]
        if rep and seen.sum() - seen[rep].sum() > 1:        # a video that repeats frames: fill those in too
            seen[rep] = False
        d[~seen] = np.nan
        palms[~seen] = np.nan
        if seen.sum() == 0:
            out[side] = (None, seen, None)
            continue
        palm_rot = palms                     # raw (T,3,3) with NaN where unseen; filtered in apply_fingers
        tt = np.arange(T)
        flat = d.reshape(T, -1)
        for c in range(flat.shape[1]):
            flat[:, c] = np.interp(tt, tt[seen], flat[seen, c])
        sg = frames_at(1.0, fps)                      # light smooth: sigma 1 frame at 24 fps
        rk = max(1, int(round(3 * sg)))
        k = np.exp(-0.5 * (np.arange(-rk, rk + 1) / sg) ** 2)
        k /= k.sum()
        flat = np.stack([np.convolve(np.pad(flat[:, c], rk, mode="edge"), k, mode="valid") for c in range(flat.shape[1])], 1)
        d = flat.reshape(T, 5, 3, 3)
        out[side] = (d / np.linalg.norm(d, axis=-1, keepdims=True), seen, palm_rot)
    return out


def apply_fingers(names, parents, loc_t, loc_q, rest_t, rest_q, idx, fingers, cam_to_world=None, hinge_max_deg=110.0,
                  fps=REF_FPS):
    """Hand orientation and fingers from FAH.
    Hand: when cam_to_world is given, the Skyrim hand is turned so that its palm frame matches FAH's palm frame
    (FAH is the hand specialist; FAB's wrist estimate turned salutes into waves, in-game run 5). The wrist position
    is unchanged (FAB + contact IK). Fingers: each Skyrim finger bone is pointed along the FAH segment
    (knuckle -> tip, in hand space), chain by chain. Skyrim palm frame from the rest positions of the hand and its
    index / middle / pinky base bones."""
    T = loc_t.shape[0]
    rp, rq = fk_world(names, parents, rest_t[None], [rest_q[b:b + 1] for b in range(len(names))])
    report = {}
    for side, (dirs, seen, palm_rot) in fingers.items():
        if dirs is None:
            report[side] = "no hand seen"
            continue
        fn = FINGER_NAMES[side]
        hd = idx[f"NPC {side} Hand [{side}Hnd]"]
        hq = rq[hd][0]
        to_hand = lambda p: hq.inv().apply(p - rp[0, hd])
        Fsk = _palm_frame(np.zeros(3), to_hand(rp[0, idx[fn[3]]]), to_hand(rp[0, idx[fn[6]]]), to_hand(rp[0, idx[fn[12]]]))
        target_hand = np.einsum("ij,tfkj->tfki", Fsk, dirs)          # palm coords -> Skyrim hand space
        _, wq = fk_world(names, parents, loc_t, loc_q)
        hand_q = wq[hd]
        if cam_to_world is not None and palm_rot is not None:
            old = hand_q
            raw_ok = ~np.isnan(palm_rot[:, 0, 0])
            # 1. per-frame plausibility BEFORE any filling/smoothing: FAH frames that disagree with FAB's wrist by
            #    > 90 deg are left/right mislabels or back-to-front palms (one-frame flips) -> treated as unseen
            fah_raw = np.full((T, 4), np.nan)
            ti = np.where(raw_ok)[0]
            fah_raw[ti] = R.from_matrix(cam_to_world.as_matrix()[None] @ palm_rot[ti] @ Fsk.T).as_quat()
            dis = np.full(T, np.inf)
            dis[ti] = np.degrees((old[ti].inv() * R.from_quat(fah_raw[ti])).magnitude())
            good = raw_ok & (dis <= 90.0)
            if good.sum() == 0:
                report[side + " hand turn vs FAB"] = "FAH orientation rejected in every frame; FAB kept"
            else:
                # 2. fill gaps between good frames (slerp, nearest at the ends), then sign-continuous light smooth
                tg = np.where(good)[0]
                fq = (Slerp(tg, R.from_quat(fah_raw[tg]))(np.clip(np.arange(T), tg[0], tg[-1])) if len(tg) > 1
                      else R.from_quat(np.repeat(fah_raw[tg[:1]], T, 0))).as_quat()
                for i in range(1, T):
                    if (fq[i] * fq[i - 1]).sum() < 0:
                        fq[i] *= -1
                sg = frames_at(1.0, fps)              # sigma 1 frame at 24 fps
                rk = max(1, int(round(3 * sg)))
                k1 = np.exp(-0.5 * (np.arange(-rk, rk + 1) / sg) ** 2)
                k1 /= k1.sum()
                fq = np.stack([np.convolve(np.pad(fq[:, c], rk, mode="edge"), k1, mode="valid") for c in range(4)], 1)
                fah_q = R.from_quat(fq / np.linalg.norm(fq, axis=1, keepdims=True))
                # 3. soft guard on what is left: full FAH within 60 deg of FAB, fading to FAB by 100 deg
                delta = old.inv() * fah_q
                change = np.degrees(delta.magnitude())
                w_raw = np.clip((100.0 - change) / 40.0, 0, 1)
                sg = frames_at(2.0, fps)          # sigma 2 frames at 24 fps
                rk = max(1, int(round(4 * sg / 2.0)))
                k = np.exp(-0.5 * (np.arange(-rk, rk + 1) / sg) ** 2)
                k /= k.sum()
                w = np.convolve(np.pad(w_raw, rk, mode="edge"), k, mode="valid")
                # never above the raw limit: smoothing must not leak weight into near-180 deg frames, where the
                # rotation's direction is ambiguous and flips sign frame to frame (that leak caused an 84 deg pop)
                w = np.minimum(w, w_raw)
                hand_q = old * R.from_rotvec(delta.as_rotvec() * w[:, None])
                loc_q[hd] = wq[parents[hd]].inv() * hand_q
                report[side + " hand turn vs FAB"] = (
                    f"FAH frames kept {int(good.sum())}/{int(raw_ok.sum())} (rejected {int((raw_ok & ~good).sum())} "
                    f"implausible); turn mean {change.mean():.0f}, max {change.max():.0f} deg; "
                    f"full FAH in {int((w > 0.99).sum())}/{T} frames")
        # flexion axis of the finger hinges: across the palm (pinky -> index), in hand space
        flex_hand = Fsk[:, 1] / np.linalg.norm(Fsk[:, 1])
        # which way is "toward the palm" around that axis: read from Skyrim's rest pose, whose first finger joints
        # are curled 15-19 deg (right hand +, left hand -). In-game run 7: without a direction, salute fingers
        # bent BACKWARD (FAH's straight fingers wobbling past straight were allowed to hyperextend up to 110 deg).
        P0 = [to_hand(rp[0, idx[fn[3 * 2 + k]]]) for k in range(3)]                 # middle finger at rest
        u0, v0 = P0[1] - P0[0], P0[2] - P0[1]
        u0, v0 = u0 - (u0 @ flex_hand) * flex_hand, v0 - (v0 @ flex_hand) * flex_hand
        flex_sign = 1.0 if flex_hand @ np.cross(u0, v0) >= 0 else -1.0
        lo, hi = np.radians(-10.0), np.radians(hinge_max_deg)                          # extension .. flexion
        for fi in range(5):
            parent_q = hand_q
            prev_dir = None
            for k in range(3):
                b = idx[fn[3 * fi + k]]
                lr = R.from_quat(np.repeat(rest_q[b].as_quat()[None], T, 0))
                cand = parent_q * lr
                # the bone's own axis: toward its child; the last bone continues its parent segment
                axis_local = rest_t[idx[fn[3 * fi + k + 1]]] if k < 2 else rest_q[b].inv().apply(rest_t[b])
                cur = cand.apply(np.repeat((axis_local / np.linalg.norm(axis_local))[None], T, 0))
                tgt = hand_q.apply(target_hand[:, fi, k])
                if fi >= 1 and k >= 1:
                    # middle and tip joints of the four fingers are hinges (in-game run 6: sideways bends from
                    # noisy FAH joints squished the finger mesh): rotate only about the palm's cross axis, and the
                    # joint angle (previous segment -> this one) stays within -10..+110 deg toward the palm
                    a = hand_q.apply(np.repeat(flex_hand[None], T, 0))
                    proj = lambda v: v - (v * a).sum(1, keepdims=True) * a
                    pp, cp, tp = proj(prev_dir), proj(cur), proj(tgt)
                    sang = lambda u, v: np.arctan2((a * np.cross(u, v)).sum(1), (u * v).sum(1))
                    want = np.clip(flex_sign * sang(pp, tp), lo, hi) * flex_sign    # clamped joint angle
                    have = sang(pp, cp)                                              # joint angle at the candidate
                    q = R.from_rotvec(a * (want - have)[:, None]) * cand
                else:
                    q = min_rot_batch(cur, tgt) * cand              # knuckles and thumb: free swing, no twist
                prev_dir = q.apply(np.repeat((axis_local / np.linalg.norm(axis_local))[None], T, 0))
                loc_q[b] = parent_q.inv() * q
                parent_q = q
        report[side] = f"seen {int(seen.sum())}/{T} frames (gaps interpolated)"
    return report


def blend_to_start(out_q, out_t, k):
    """Ease the last k frames into frame 0 (smoothstep weights), so a looping idle has no pop at the seam.
    The last frame equals frame 0 exactly."""
    F = out_t.shape[0]
    k = min(k, F - 1)
    if k <= 0:
        return out_q, out_t
    w = np.zeros(F)
    s = np.arange(1, k + 1) / k
    w[F - k:] = s * s * (3 - 2 * s)
    new_q = []
    for q in out_q:
        a = q.as_quat()
        b = np.repeat(a[:1], F, 0)
        b[(a * b).sum(1) < 0] *= -1                       # shortest arc
        m = (1 - w)[:, None] * a + w[:, None] * b
        new_q.append(R.from_quat(m / np.linalg.norm(m, axis=1, keepdims=True)))
    new_t = (1 - w)[:, None, None] * out_t + w[:, None, None] * out_t[:1]
    return new_q, new_t


FLAT_FOOT_MAX_DEG = 35.0    # a planted sole counts for the level only when it is this close to the chest's "up"
# Lowest the pelvis bone may go (units above the ground): the game's own idlesit_crosslegged has it at 8.4 (lying
# down, idlelaydown: 9.7; kneeling: 23-33), measured 2026-12-04 from Skyrim - Animations.bsa.
PELVIS_FLOOR = 8.4
BODY_FLOOR = 3.0            # any other body bone (knee, elbow, hand, back, head) stays this far above the ground
FLOOR_SKIP = ("Root", "COM", "Weapon", "Shield", "Magic", "Item", "Camera", "Pauldron", "Quiver", "Bolt", "Anus",
              "Belly", "Breast", "Butt", "Genital", "Tail",   # not body parts that rest on the ground
              "UpperArm", "Upperarm", "Forearm", "Hand", "Finger")   # arms: bent onto the floor instead (hand_floor)


MAX_LEVEL_DEG = 25.0        # a level correction larger than this is not believed: the camera's own up is used


def _level_cap(up, level_src):
    """A real camera is rarely tilted much, so the feet / chest level is used only while it stays within
    MAX_LEVEL_DEG of the camera's up. More than that means the reference lies (a creature on its toes: soles facing
    backwards turned a werewolf clip by 79 deg; a hunched chest; request, 2026-12-04). Saved clips: 1-20 deg, so only
    those cases change. Returns (up, level_src)."""
    tilt = float(np.degrees(np.arccos(np.clip(up[2] / max(np.linalg.norm(up), 1e-9), -1.0, 1.0))))
    if tilt <= MAX_LEVEL_DEG:
        return up, level_src
    return np.array([0.0, 0.0, 1.0]), (f"the camera (the {level_src} said {tilt:.0f} deg, more than "
                                       f"{MAX_LEVEL_DEG:.0f}: not believed)")


LEVEL_MODES = ("auto", "camera", "upright")   # job "level" (the window asks at every Make from a video)


def _choose_up(feet_up, wsum, chest_up, level="auto", n=None):
    """Which way is up for the clip-wide level. level: "auto" = planted flat feet when there are any, otherwise the
    camera as filmed; "camera" = always the camera's own up (lying down, getting up, out of bed); "upright" = flat
    feet, otherwise the chest made upright (the 2026-12-04 sitting fix). Request, 2026-12-05: "upright" lifted a
    cross-legged couple's knees by ~8 cm (their chests leant 19 deg toward the camera), so auto now falls back to
    the camera. Returns (up, level_src)."""
    who = f" of {n} people" if n else ""
    if level not in LEVEL_MODES:
        level = "auto"
    if level == "camera":
        return np.array([0.0, 0.0, 1.0]), "the camera (as filmed; chosen)"
    if wsum > 3.0:
        up, src = feet_up, f"planted feet{who} (weight {wsum:.1f} foot-frames)"
    elif level == "upright":
        up, src = chest_up, "chests made upright (no feet planted flat; chosen: Sit up straight)"
    else:
        return np.array([0.0, 0.0, 1.0]), "the camera (no feet planted flat, e.g. sitting, kneeling or lying)"
    return _level_cap(up, src)


def _level_gaze(delta):
    """posture="creature": the turn that makes the head's average facing over the clip level, keeping its nods.
    The body tracker's face model is human: on a wolf it reads the top of the long muzzle as a face looking down, so
    a werewolf looking straight ahead came out 40-58 deg nose-down (request, 2026-12-04). delta: the head's world turn
    from its rest pose (T,); Skyrim skeletons face +Y at rest."""
    f = delta.apply(np.tile([0.0, 1.0, 0.0], (len(delta), 1)))
    pitch = np.arctan2(f[:, 2], np.linalg.norm(f[:, :2], axis=1))
    yaw = np.arctan2(f[:, 1], f[:, 0])
    p2 = pitch - pitch.mean()
    tgt = np.stack([np.cos(p2) * np.cos(yaw), np.cos(p2) * np.sin(yaw), np.sin(p2)], 1)
    return min_rot_batch(f, tgt)


def _feet_up(D, contact):
    """Level: planted feet (heel AND toe static contact) must be flat, so the mean sole "up" of the retargeted feet,
    weighted by contact confidence, should be +Z. Returns (summed up vector / weight, weight).
    Only soles within FLAT_FOOT_MAX_DEG of the chest's up count: a foot can touch the ground without standing flat on
    its sole (sitting cross-legged, kneeling), and levelling on those tipped a seated couple back by 63 deg (request,
    2026-12-04). Standing / dancing clips keep 87-100% of their foot weight (level within 0.5 deg of before);
    with no flat foot left, the caller falls back to the chest."""
    ups, wts = [], []
    chest_up = D[9].apply([0, 0, 1])
    for bn, (j, heel, toe) in FOOT_FLAT.items():
        sole = D[j].apply([0, 0, 1])                       # SMPL rest has flat feet: D_j alone (not D_j*A)
        flat = np.degrees(np.arccos(np.clip((sole * chest_up).sum(1), -1.0, 1.0))) <= FLAT_FOOT_MAX_DEG
        w = np.minimum(contact[:, heel], contact[:, toe]) * flat
        ups.append(sole * w[:, None])
        wts.append(w)
    wsum = float(np.sum(wts))
    return np.sum(ups, axis=(0, 1)) / max(wsum, 1e-9), wsum


def pair_scene(pkl, people, skel_xml, smooth_sigma=2.0, level="auto"):
    """Shared frame for a multi-person scene (OStim: every actor is placed on the same spot and the animations carry
    the offsets). One level for everyone (all planted feet together), one heading (the camera stays at +Y, so the
    partners face each other the way they do in the video), and each person's position from FAB's camera
    translation, scaled to the Skyrim body (Skyrim head-to-foot / SMPL head-to-foot) and centred on the group.
    Returns dict(C, level_src, xy={person: (T, 2) COM ground position in Skyrim units}, k, origin, gap)."""
    names, parents, rest_t, rest_q = load_skeleton_rest(skel_xml)
    idx = {n: i for i, n in enumerate(names)}
    B = len(names)
    rp, _ = fk_world(names, parents, rest_t[None], [rest_q[b:b + 1] for b in range(B)])
    Js = load_smpl_rest_joints()
    k = (rp[0, idx["NPC Head [Head]"], 2] - rp[0, idx["NPC R Foot [Rft ]"], 2]) / (Js[15, 1] - Js[8, 1])
    Pm, Mt = R.from_matrix(P), R.from_matrix(M.T)
    ups, wsum, cams, chest = np.zeros(3), 0.0, {}, []
    for p in people:
        pose, fps_in, contact, cam_t, _ = load_fab(pkl, p)
        W = fk_rot([R.from_rotvec(pose[:, j]) for j in range(24)])
        D = [Pm * W[j] * Mt for j in range(24)]
        u, w = _feet_up(D, contact)
        ups, wsum = ups + u * w, wsum + w
        chest.append(D[9].apply([0, 0, 1]).mean(0))
        cams[p] = np.asarray(cam_t, float)
    up, level_src = _choose_up(ups / max(wsum, 1e-9), wsum, np.mean(chest, 0), level, len(people))
    C1 = min_rot(up, np.array([0, 0, 1.0]))
    toward_cam = C1.apply([0, 1.0, 0])        # +Y before levelling = toward the camera
    toward_cam[2] = 0
    C = min_rot(toward_cam, np.array([0, 1.0, 0])) * C1
    pos = {p: (C * Pm).apply(cams[p]) * k for p in people}           # Skyrim units, shared frame
    if smooth_sigma > 0:
        smooth_sigma = frames_at(smooth_sigma, fps_in)  # sigma: frames at 24 fps
        r = int(3 * smooth_sigma)
        ker = np.exp(-0.5 * (np.arange(-r, r + 1) / smooth_sigma) ** 2)
        ker /= ker.sum()
        pos = {p: np.stack([np.convolve(np.pad(v[:, i], r, mode="edge"), ker, mode="valid") for i in range(3)], 1)
               for p, v in pos.items()}
    origin = np.mean([v[:, :2].mean(0) for v in pos.values()], 0)
    xy = {p: v[:, :2] - origin for p, v in pos.items()}
    gap = None
    if len(people) == 2:
        a, b = people
        gap = np.linalg.norm(xy[a] - xy[b], axis=1)
    return dict(C=C, level_src=level_src, xy=xy, k=float(k), origin=origin, gap=gap, people=list(people))


def retarget(pkl, skel_xml, fps_out=30.0, loop_blend=0.0, foot_lock=True, airborne=True, hand_ik=True,
             hands_pkl=None, shoulder_lift=True, hand_orient=True, body="male", ua_twist=True, tweaks=None,
             person=None, scene=None, posture="performer", level="auto", seat_lock=True):
    """posture: "performer" (a person acting the part: the skeleton keeps its own build, e.g. a werewolf's hunch) or
    "creature" (the video shows the creature itself: spine, neck and feet follow the video too; CREATURE_ALIGN).
    scene: from pair_scene() for a multi-person (OStim) scene: shared level/heading and this person's position
    relative to the scene centre (person must be one of the scene's people). None = one person, in place.
    seat_lock (scenes): a person sitting on the ground keeps the seat (seat_hold) instead of sliding with the
    tracker's distance estimate."""
    names, parents, rest_t, rest_q = load_skeleton_rest(skel_xml)
    idx = {n: i for i, n in enumerate(names)}
    B = len(names)
    # rest world
    rp, rq = fk_world(names, parents, rest_t[None], [rest_q[b:b + 1] for b in range(B)])
    rest_wp, rest_wq = rp[0], [q[0] for q in rq]
    Js = load_smpl_rest_joints()

    # A_b: Skyrim rest direction -> SMPL T-pose direction (in Skyrim axes)
    A = {}
    for bn, (j, child, jc) in MAP.items():
        if bn not in idx:
            continue
        if posture == "creature" and bn in CREATURE_ALIGN and CREATURE_ALIGN[bn][0] in idx:
            child, jc = CREATURE_ALIGN[bn]          # the video shows the creature: follow its spine / feet too
        if child is None or child not in idx:
            A[bn] = R.identity()
        else:
            d_sk = rest_wp[idx[child]] - rest_wp[idx[bn]]
            d_smpl = M @ (Js[jc] - Js[j])
            A[bn] = min_rot(d_sk, d_smpl)

    # SMPL world rotations -> Skyrim world deltas
    pose, fps_in, contact, cam_t, fab_meta = load_fab(pkl, person)
    T = len(pose)
    W = fk_rot([R.from_rotvec(pose[:, j]) for j in range(24)])
    Pm, Mt = R.from_matrix(P), R.from_matrix(M.T)
    D = [Pm * W[j] * Mt for j in range(24)]
    if scene is None:
        # clip-wide correction C, part 1: level (see _feet_up); part 2: turn the person's mean facing to +Y
        up, wsum = _feet_up(D, contact)
        up, level_src = _choose_up(up, wsum, D[9].apply([0, 0, 1]).mean(0), level)
        C1 = min_rot(up, np.array([0, 0, 1.0]))
        fwd = (C1 * D[0]).apply([0, 1, 0]).mean(0)
        fwd[2] = 0
        C2 = min_rot(fwd, np.array([0, 1.0, 0]))
        C = C2 * C1
    else:
        # two-person scene: one ground and one heading for everyone, so the partners keep their real facing
        C, level_src = scene["C"], scene["level_src"]
        up = C.inv().apply([0, 0, 1.0])          # the direction that was turned to +Z (for the report)
    D = [C * d for d in D]

    # target world rotations, then locals (in hierarchy order: parents come first in the bone list)
    wq = [None] * B
    loc_q = [None] * B
    for b in range(B):
        pb, bn = parents[b], names[b]
        if bn in A:
            j = MAP[bn][0]
            wq[b] = D[j] * A[bn] * R.from_quat(np.repeat(rest_wq[b].as_quat()[None], T, 0))
            if posture == "creature" and bn == "NPC Head [Head]":
                wq[b] = _level_gaze(D[j] * A[bn]) * wq[b]
            loc_q[b] = (wq[pb].inv() * wq[b]) if pb >= 0 else wq[b]
        else:
            loc_q[b] = R.from_quat(np.repeat(rest_q[b].as_quat()[None], T, 0))
            wq[b] = (wq[pb] * loc_q[b]) if pb >= 0 else loc_q[b]

    # shoulders: lift the clavicle with arm elevation (before positions and IK, which depend on it)
    # body preset, then manual tweaks on top (GUI / job file): floor, ratio, ua_cancel, hinge_max_deg
    preset = dict(BODY_PRESETS[body], ua_cancel=0.5, hinge_max_deg=110.0)
    preset.update({k: v for k, v in (tweaks or {}).items() if v is not None})
    rhythm_report = (shoulder_rhythm(names, parents, rest_t, rest_q, idx, loc_q, ratio=preset["ratio"],
                                     floor=preset["floor"]) if shoulder_lift else {})

    # translations: rest locals; COM horizontal foot lock, then vertical ground snap
    loc_t = np.repeat(rest_t[None], T, 0)
    wp, _ = fk_world(names, parents, loc_t, loc_q)
    if scene is None:
        lock_xy = foot_lock_offsets(wp, contact, idx, fps=fps_in) if foot_lock else np.zeros((T, 2))
    else:   # where this person stands relative to the scene centre (camera tracking), so partners don't overlap
        lock_xy = scene["xy"][person] - wp[:, idx["NPC COM [COM ]"], :2]
    loc_t[:, idx["NPC COM [COM ]"], :2] += lock_xy
    wp, _ = fk_world(names, parents, loc_t, loc_q)
    feet = [idx[f] for f in FEET if f in idx]
    rest_min = rest_wp[feet, 2].min()
    dz = rest_min - wp[:, feet, 2].min(1)
    lift, air_w = airborne_lift(dz, cam_t, contact, C * Pm, fps=fps_in) if airborne else (np.zeros(T), np.zeros(T))
    dz = dz + lift
    # seated / lying: the feet rule alone let a cross-legged pelvis sink below the ground (feet ride above the hips);
    # the pelvis may not go lower than the game's own lowest pelvis (sitting on the ground)
    seat = np.zeros(T)
    if "NPC Pelvis [Pelv]" in idx:
        pz = wp[:, idx["NPC Pelvis [Pelv]"], 2] + dz
        seat = np.maximum(0.0, PELVIS_FLOOR - pz)
        dz = dz + seat
    # kneeling / lying / crawling: no other body part (knees, hands, back, head) may go through the floor either
    # (a kneeling werewolf on its long feet went 30-60 units under it; request, 2026-12-04)
    body = [i for i, n in enumerate(names) if n.startswith("NPC ") and i not in feet
            and not any(k in n for k in FLOOR_SKIP)]
    if body:
        low = (wp[:, body, 2] + dz[:, None]).min(1)
        rise = np.maximum(0.0, BODY_FLOOR - low)
        dz = dz + rise
        seat = seat + rise
    info_seat = (int((seat > 0).sum()), float(seat.max())) if seat.max() > 0 else None
    loc_t[:, idx["NPC COM [COM ]"], 2] += dz
    seat_report = "off" if scene is None or not seat_lock else "not seated"
    if scene is not None and seat_lock:
        wp2, _ = fk_world(names, parents, loc_t, loc_q)
        hold, n_seat = seat_hold(wp2, idx, rest_wp, fps_in)
        if n_seat:
            loc_t[:, idx["NPC COM [COM ]"], :2] += hold
            seat_report = (f"seated {n_seat} of {T} frames: kept on the seat (slide removed: up to "
                           f"{np.linalg.norm(hold, axis=1).max() * CM_PER_UNIT:.0f} cm)")
    floor_report = hand_floor(names, parents, loc_t, loc_q, idx, fps=fps_in)

    # contact IK: hands that touch the head land on the Skyrim head (scale = body height ratio)
    ik_report = {}
    if hand_ik:
        Pp = smpl_positions(W, Js)
        k = (rest_wp[idx["NPC Head [Head]"], 2] - rest_wp[idx["NPC R Foot [Rft ]"], 2]) / (Js[15, 1] - Js[8, 1])
        # Pp is in camera coordinates (W maps SMPL body -> camera), so camera -> Skyrim world is C * P
        ik_report = hand_head_ik(names, parents, loc_t, loc_q, idx, Pp, C * Pm, k)

    # fingers from FAH (after the arm IK, so they ride on the final hand orientation)
    finger_report = {}
    if hands_pkl:
        finger_report = apply_fingers(names, parents, loc_t, loc_q, rest_t, rest_q, idx, load_fah_fingers(hands_pkl, T, fab_meta if person is not None else None, fps=fps_in),
                                      hinge_max_deg=preset["hinge_max_deg"],
                                      cam_to_world=(C * Pm) if hand_orient else None, fps=fps_in)

    # forearm twist bones (after IK, which changes the wrist relative to the forearm): share of the hand's twist
    # about the forearm axis, by the twist bone's position along the forearm
    twist_report = forearm_twist(rest_t, rest_q, idx, loc_q)
    ua_twist_report = upperarm_twist(rest_t, rest_q, idx, loc_q, preset["ua_cancel"]) if ua_twist else {}

    # resample to fps_out
    dur = (T - 1) / fps_in
    n_out = int(round(dur * fps_out)) + 1
    t_in = np.arange(T) / fps_in
    t_out = np.minimum(np.arange(n_out) / fps_out, t_in[-1])
    out_q = [Slerp(t_in, loc_q[b])(t_out) for b in range(B)]
    out_t = np.stack([np.stack([np.interp(t_out, t_in, loc_t[:, b, k]) for k in range(3)], -1) for b in range(B)], 1)
    if loop_blend > 0:
        out_q, out_t = blend_to_start(out_q, out_t, int(round(loop_blend * fps_out)))
    info = dict(frames_in=T, fps_in=fps_in, frames_out=n_out, duration=(n_out - 1) / fps_out,
                person=person, person_coverage=fab_meta["coverage"], person_held_frames=fab_meta["held"],
                loop_blend_frames=int(round(loop_blend * fps_out)),
                foot_lock_range=tuple(float(v) for v in np.ptp(lock_xy, 0).round(1)),
                airborne_frames=[int(i) for i in np.where(air_w > 0.5)[0]],
                max_lift=float(lift.max().round(1)),
                level=level_src,
                hands_on_floor={s: f"{n} frames, up to {c:.0f} cm" for s, (n, c) in floor_report.items()} or "no",
                seat_hold=seat_report,
                seated=(f"body lifted onto the ground in {info_seat[0]} frames (up to {info_seat[1]:.1f} units)"
                        if info_seat else "no"),
                hand_head_ik={s: f"max weight {w:.2f}, {n} frames > 0.5" for s, (w, n) in ik_report.items()},
                fingers=finger_report or "off (no --hands)",
                body=f"{body} (shoulder floor {preset['floor']:+.1f} units, lift ratio {preset['ratio']})",
                shoulder_rhythm={s: f"arm elevation max {e:.0f} deg, clavicle lift max {l:.1f} deg"
                                 for s, (e, l) in rhythm_report.items()},
                upperarm_twist=ua_twist_report,
                dz_range=(float(dz.min()), float(dz.max())), twist_fracs=twist_report,
                A_deg={k: float(np.degrees(v.magnitude())) for k, v in A.items()},
                C_deg=float(np.degrees(C.magnitude())), level_source=level_src,
                level_tilt_deg=float(np.degrees(np.arccos(np.clip(up[2] / np.linalg.norm(up), -1, 1)))),
                chest_lean_after_level_deg=float(np.degrees(np.arccos(np.clip(
                    (C * D[9]).apply([0, 0, 1]).mean(0)[2] / np.linalg.norm((C * D[9]).apply([0, 0, 1]).mean(0)),
                    -1, 1)))))
    return names, parents, out_t, out_q, info


# ---------------- couples / groups: corrections between actors (OStim scenes) ----------------
# The tracker rebuilds each person separately from one camera, so the distance between people toward/away from the
# camera is a guess (in-game 2026-11-29: hands that should hold stayed apart; a hug put the bodies inside each
# other). BodySlide changes body shapes but not the skeleton, so we only correct what is wrong for ANY body: spines
# passing through each other, and hands that nearly meet. Fine spacing for a given body is OStim's Align menu.
PAIR_TORSO = ["NPC Pelvis [Pelv]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]"]
MIN_TORSO_GAP = 16.0      # units (~23 cm) between the two spines, ground plane: a chest-to-chest hug of slim bodies
PARTNER_HAND_GAP = 7.0    # units (~10 cm) wrist to wrist when two hands hold
PARTNER_HAND_NEAR = 12.0  # hands closer than this (wrists, units) are pulled fully into the hold ...
PARTNER_HAND_FAR = 24.0   # ... fading to no pull at this distance


def _gauss(x, sigma):
    if sigma <= 0:
        return x
    r = max(1, int(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    if x.ndim == 1:
        return np.convolve(np.pad(x, r, mode="edge"), k, mode="valid")
    return np.stack([_gauss(x[:, c], sigma) for c in range(x.shape[1])], 1)


def _dilate(x, r):
    return np.array([x[max(0, i - r): i + r + 1].max() for i in range(len(x))]) if r > 0 else x


def partner_spacing(names, parents, actors, fps, min_gap=MIN_TORSO_GAP, ease_s=0.3, passes=4):
    """actors: list of (out_t, out_q), changed in place (COM ground position). Wherever two actors' spines come
    closer than min_gap (closest of pelvis / spine1 / spine2, ground plane), both are pushed apart by half the
    shortfall each, along the line between them; the push eases in and out over ease_s. The closest spine points
    change as the bodies move, so this repeats (up to `passes`) until the gap holds."""
    first = None
    for _ in range(passes):
        rep, worst = _spacing_pass(names, parents, actors, fps, min_gap, ease_s)
        first = first or rep
        if worst < 0.5:
            break
    d_after = _spacing_pass(names, parents, actors, fps, min_gap, ease_s, dry=True)[1]
    return first + [f"after: closest shortfall {d_after:.1f} u"]


def _spacing_pass(names, parents, actors, fps, min_gap, ease_s, dry=False):
    idx = {n: i for i, n in enumerate(names)}
    tor, com = [idx[n] for n in PAIR_TORSO], idx["NPC COM [COM ]"]
    wp = [fk_world(names, parents, t, q)[0] for t, q in actors]
    F = min(len(w) for w in wp)
    offs = [np.zeros((F, 2)) for _ in actors]
    report, worst = [], 0.0
    r = max(1, int(round(ease_s * fps)))
    for i in range(len(actors)):
        for j in range(i + 1, len(actors)):
            A, B = wp[i][:F, tor, :2], wp[j][:F, tor, :2]
            d = np.linalg.norm(A[:, :, None] - B[:, None], axis=-1).min((1, 2))
            need = np.clip(min_gap - d, 0, None)
            worst = max(worst, float(need.max()))
            if dry:
                continue
            if need.max() <= 0:
                report.append(f"{i + 1}-{j + 1}: closest {d.min():.0f} u, no push")
                continue
            push = np.minimum(_gauss(_dilate(need, r), r / 2), need.max())
            u = _gauss(A.mean(1) - B.mean(1), r)                 # smoothed direction j -> i
            n = np.linalg.norm(u, axis=1, keepdims=True)
            u = np.where(n > 1e-6, u / np.maximum(n, 1e-9), np.array([1.0, 0.0]))
            offs[i] += u * push[:, None] / 2
            offs[j] -= u * push[:, None] / 2
            report.append(f"{i + 1}-{j + 1}: closest {d.min():.0f} u, pushed apart in {int((push > 0.5).sum())} "
                          f"frames (max {need.max():.0f} u)")
    if not dry:
        for (t, _), o in zip(actors, offs):
            t[:F, com, :2] += o
    return report, worst


CM_PER_UNIT = 1.4288


def partner_offset(names, parents, actors, fps, distance_cm=0.0, side_cm=0.0, up_cm=0.0, smooth_s=0.5, weight=None):
    """The user's own partner position (sliders), actors changed in place (COM). distance: + further apart,
    - closer, along the line between actor 1 and actor 2 (followed frame by frame, smoothed over smooth_s, so it
    also holds when they circle each other); side: + to actor 1's right as they face actor 2; both split half and
    half between the two, so the pair stays centred. up: actor 2 only, + higher (e.g. a taller partner).
    With 3-4 actors it moves actor 2 against actor 1 only. weight: optional (frames,) 0-1 (a Studio time range)."""
    if len(actors) < 2 or not (distance_cm or side_cm or up_cm):
        return []
    idx = {n: i for i, n in enumerate(names)}
    pel, com = idx["NPC Pelvis [Pelv]"], idx["NPC COM [COM ]"]
    w1 = fk_world(names, parents, *actors[0])[0]
    w2 = fk_world(names, parents, *actors[1])[0]
    F = min(len(w1), len(w2))
    u = _gauss(w2[:F, pel, :2] - w1[:F, pel, :2], max(1.0, smooth_s * fps))
    n = np.linalg.norm(u, axis=1, keepdims=True)
    u = np.where(n > 1e-6, u / np.maximum(n, 1e-9), np.array([0.0, 1.0]))
    right = np.stack([u[:, 1], -u[:, 0]], 1)
    move = (u * distance_cm + right * side_cm) / CM_PER_UNIT          # actor 2 relative to actor 1, units
    w = np.ones(F) if weight is None else np.asarray(weight, float)[:F]
    actors[0][0][:F, com, :2] -= move / 2 * w[:, None]
    actors[1][0][:F, com, :2] += move / 2 * w[:, None]
    actors[1][0][:F, com, 2] += up_cm / CM_PER_UNIT * w
    return [f"actor 2 vs actor 1: {distance_cm:+.0f} cm {'further' if distance_cm >= 0 else 'closer'}, "
            f"{side_cm:+.0f} cm sideways, {up_cm:+.0f} cm up"]


def actor_offsets(names, actors, offsets, weight=None):
    """Per-actor position (request, 2026-12-04: "an adjustment of xyz for each character"). offsets: one (x, y, z) in cm
    per actor, in the scene as seen in the video: x + = to the right in the video, y + = toward the camera, z + = up.
    The whole actor moves (COM), changed in place. Scene axes (pair_scene): +Y toward the camera, and a person on the
    right of the video has the lower X (checked on the waving couple), so video-right is -X."""
    com = {n: i for i, n in enumerate(names)}["NPC COM [COM ]"]
    lines = []
    for a, (t, _q) in enumerate(actors):
        if a >= len(offsets):
            break
        x, y, z = (float(v or 0) for v in offsets[a])
        if not (x or y or z):
            continue
        w = np.ones(len(t)) if weight is None else np.asarray(weight, float)[:len(t)]
        t[:len(w), com, 0] -= x / CM_PER_UNIT * w
        t[:len(w), com, 1] += y / CM_PER_UNIT * w
        t[:len(w), com, 2] += z / CM_PER_UNIT * w
        lines.append(f"actor {a + 1}: {x:+.0f} cm right, {y:+.0f} cm toward the camera, {z:+.0f} cm up")
    return lines


def partner_hands(names, parents, actors, rest_t, rest_q, ua_cancel, gap=PARTNER_HAND_GAP,
                  near=PARTNER_HAND_NEAR, far=PARTNER_HAND_FAR, sigma=2.0):
    """actors: list of (out_t, out_q), changed in place. Where a hand of one actor comes near a hand of another,
    both arms bend (two-bone IK) so the wrists meet `gap` apart, halfway between them. Each hand holds at most one
    other hand per frame (closest pairs first). Weight 1 below `near`, 0 above `far` (smoothstep), smoothed in time."""
    idx = {n: i for i, n in enumerate(names)}
    fk = [fk_world(names, parents, t, q) for t, q in actors]
    F = min(len(w) for w, _ in fk)
    slots = [(a, s) for a in range(len(actors)) for s in ARMS]
    H = {(a, s): fk[a][0][:F, idx[ARMS[s][2]]] for a, s in slots}
    pairs = [(x, y) for n, x in enumerate(slots) for y in slots[n + 1:] if x[0] != y[0]]
    dist = {p: np.linalg.norm(H[p[0]] - H[p[1]], axis=1) for p in pairs}
    disp = {x: np.zeros((F, 3)) for x in slots}
    held = {p: 0 for p in pairs}
    for f in range(F):
        used = set()
        for p in sorted(pairs, key=lambda p: dist[p][f]):
            d = dist[p][f]
            if d >= far or p[0] in used or p[1] in used:
                continue
            used.update(p)
            s = np.clip((far - d) / (far - near), 0, 1)
            w = s * s * (3 - 2 * s)
            a, b = H[p[0]][f], H[p[1]][f]
            mid, v = (a + b) / 2, a - b
            u = v / d if d > 1e-6 else np.zeros(3)
            disp[p[0]][f] = w * (mid + u * gap / 2 - a)
            disp[p[1]][f] = w * (mid - u * gap / 2 - b)
            held[p] += int(w > 0.5)
    report = [f"actor {p[0][0] + 1} {p[0][1]} hand + actor {p[1][0] + 1} {p[1][1]} hand: {n} frames held"
              for p, n in held.items() if n]
    for a, (t, q) in enumerate(actors):
        wp, wq = fk[a]
        changed = False
        for s in ARMS:
            dv = _gauss(disp[(a, s)], sigma)
            if np.abs(dv).max() < 0.05:
                continue
            Tg = wp[:, idx[ARMS[s][2]]].copy()
            Tg[:F] += dv
            arm_to(parents, q, idx, wp, wq, s, Tg)
            changed = True
        if changed:
            forearm_twist(rest_t, rest_q, idx, q)
            upperarm_twist(rest_t, rest_q, idx, q, ua_cancel[a])
    return report or ["no hands came near each other"]


# ---------------- Studio: the user's own per-bone fine-tuning ----------------
STUDIO_TURN = "Whole body (turn)"         # not a bone: turns the whole body about the hips (NPC COM), degrees
TURN_SIGN = (-1.0, -1.0, 1.0)              # Whole body: + X leans forward, + Y tilts to the actor's left, + Z turns
                                           # left (seen from above). Measured on a game run facing +Y (2026-12-05).
STUDIO_BONES = ["NPC COM [COM ]", STUDIO_TURN, "NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]",
                "NPC Neck [Neck]", "NPC Head [Head]",
                "NPC L Clavicle [LClv]", "NPC L UpperArm [LUar]", "NPC L Forearm [LLar]", "NPC L Hand [LHnd]",
                "NPC R Clavicle [RClv]", "NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]",
                "NPC L Thigh [LThg]", "NPC L Calf [LClf]", "NPC L Foot [Lft ]", "NPC L Toe0 [LToe]",
                "NPC R Thigh [RThg]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]", "NPC R Toe0 [RToe]"]
STUDIO_FINGERS = [n for side in "LR" for n in FINGER_NAMES[side]]
STUDIO_POSITION = "NPC COM [COM ]"          # this row moves the whole body (cm); every other row turns a bone (deg)
# Move rows (request, 2026-12-05: "X, Y, Z positioning arrows ... select an individual bone and raise it or lower it",
# e.g. a thin man's knee resting on hers clips with thicker game bodies). "<bone> (move)" = cm along the animation's
# X (the actor's right) / Y (forward) / Z (up), like NPC COM. The limb bends to get there; bones keep their length.
MOVE_SUFFIX = " (move)"
STUDIO_MOVE_BONES = ["NPC Head [Head]",
                     "NPC L UpperArm [LUar]", "NPC L Forearm [LLar]", "NPC L Hand [LHnd]",
                     "NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]",
                     "NPC L Calf [LClf]", "NPC L Foot [Lft ]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]"]
STUDIO_MOVES = [b + MOVE_SUFFIX for b in STUDIO_MOVE_BONES]
# Sway rows (request, 2026-12-05: "her head turning ever so slightly back and forth with the nuzzle"; a second set of
# rings for motions like that). "<bone> (sway)" = degrees the bone swings back and forth about X / Y / Z (a sine),
# "Sway timing" = [seconds for one back-and-forth (0 = SWAY_PERIOD), offset seconds, unused] for that actor and
# adjustment. Applied by adjust.apply_studio (studio_apply with a sine weight); studio_apply itself skips them.
SWAY_SUFFIX = " (sway)"
# the bones FAB doesn't drive, for the 3D view's "All bones" (request, 2026-12-05): skirt chains, weapons and props, the
# eye, pauldrons, magic nodes (all in the 99 tracks), then bones 99-115 (item chains, wings, belly: the animation
# gets 116 tracks when one is posed). Not here: the root and look / translate / rotate helpers, the twist bones (they
# follow the arms), the cameras.
STUDIO_EXTRA_LOW = ["SkirtFBone01", "SkirtFBone02", "SkirtFBone03", "SkirtBBone01", "SkirtBBone02", "SkirtBBone03",
                    "SkirtLBone01", "SkirtLBone02", "SkirtLBone03", "SkirtRBone01", "SkirtRBone02", "SkirtRBone03",
                    "NPCEyeBone", "NPC L Pauldron", "NPC R Pauldron", "Weapon", "Shield", "Quiver", "WeaponBack",
                    "WeaponAxe", "WeaponBow", "WeaponDagger", "WeaponMace", "WeaponSword", "AnimObjectA",
                    "AnimObjectB", "AnimObjectL", "AnimObjectR", "MagicEffectsNode", "NPC L MagicNode [LMag]",
                    "NPC R MagicNode [RMag]", "NPC Head MagicNode [Hmag]"]
STUDIO_EXTRA_HIGH = ["NPC L Item01", "NPC L Item02", "NPC L Item03", "NPC R Item01", "NPC R Item02", "NPC R Item03",
                     "LeftWing1", "LeftWing2", "LeftWing3", "LeftWing4", "LeftWing5",
                     "RightWing1", "RightWing2", "RightWing3", "RightWing4", "RightWing5", "Belly"]
STUDIO_EXTRA = STUDIO_EXTRA_LOW + STUDIO_EXTRA_HIGH
STUDIO_SWAY_BONES = [b for b in STUDIO_BONES if b != STUDIO_POSITION] + STUDIO_EXTRA
STUDIO_SWAYS = [b + SWAY_SUFFIX for b in STUDIO_SWAY_BONES]
SWAY_TIMING = "Sway timing"
SWAY_PERIOD = 3.0
MOVE_KEEP_END = {"NPC L Calf [LClf]": "NPC L Foot [Lft ]", "NPC R Calf [RClf]": "NPC R Foot [Rft ]",
                 "NPC L Forearm [LLar]": "NPC L Hand [LHnd]", "NPC R Forearm [RLar]": "NPC R Hand [RHnd]"}
MOVE_SHIFT = {"NPC Head [Head]"}   # moved itself (the neck stretches / shrinks a little): head-size fixes need exact
                                   # up / down, which bending the neck can't give (request, 2026-12-05)
MOVE_IK = {"NPC L Foot [Lft ]": ("NPC L Thigh [LThg]", "NPC L Calf [LClf]"),
           "NPC R Foot [Rft ]": ("NPC R Thigh [RThg]", "NPC R Calf [RClf]"),
           "NPC L Hand [LHnd]": ("NPC L UpperArm [LUar]", "NPC L Forearm [LLar]"),
           "NPC R Hand [RHnd]": ("NPC R UpperArm [RUar]", "NPC R Forearm [RLar]")}


def studio_move(names, parents, out_t, out_q, moves, weight=None):
    """The Studio's move rows: moves {bone: [x, y, z] cm} (the animation's axes: X right, Y forward, Z up), in place.
    Knee / elbow (Calf, Forearm): the thigh / upper arm turns so the joint moves; the shin / forearm turns back toward
    where the foot / hand was (they stay close to their place, turned as before). Foot / hand: the whole leg / arm
    reaches for the new spot (two-bone IK, hip / shoulder fixed; the foot / hand keeps its turn). Head (MOVE_SHIFT):
    moved itself, exactly, the neck stretching a little. Shoulder (UpperArm): the clavicle turns. Bones keep their length, so only the part of a move the limb can make
    happens (the log says how much). weight: optional (frames,) 0-1 (a Studio range). Returns log lines."""
    T = len(out_t)
    w = np.ones(T) if weight is None else np.clip(np.asarray(weight, float)[:T], 0.0, 1.0)
    idx = {n: i for i, n in enumerate(names)}
    lines = []
    for bone, v in moves.items():
        b = idx.get(bone)
        x, y, z = (float(c or 0.0) for c in v)
        if b is None or parents[b] < 0 or not (x or y or z) or w.max() <= 0:
            continue
        d = np.array([x, y, z]) / CM_PER_UNIT
        wp, wq = fk_world(names, parents, out_t, out_q)
        before = wp[:, b].copy()
        if bone in MOVE_SHIFT:
            out_t[:, b] += wq[parents[b]].inv().apply(w[:, None] * d)     # world move -> the parent's frame
        elif bone in MOVE_IK and all(n in idx for n in MOVE_IK[bone]):
            i_s, i_e = idx[MOVE_IK[bone][0]], idx[MOVE_IK[bone][1]]
            S, E, H = wp[:, i_s], wp[:, i_e], wp[:, b]
            E2, H2 = two_bone_ik(S, E, H, H + w[:, None] * d)
            r1 = min_rot_batch(E - S, E2 - S)
            q_s = r1 * wq[i_s]
            q_e = min_rot_batch(E2 + r1.apply(H - E) - E2, H2 - E2) * r1 * wq[i_e]
            out_q[i_s] = wq[parents[i_s]].inv() * q_s
            out_q[i_e] = q_s.inv() * q_e
            out_q[b] = q_e.inv() * wq[b]                    # the foot / hand keeps its turn
        else:
            p = parents[b]
            v0 = wp[:, b] - wp[:, p]
            Rw = min_rot_batch(v0, v0 + w[:, None] * d)
            q_p = Rw * wq[p]
            out_q[p] = (wq[parents[p]].inv() * q_p) if parents[p] >= 0 else q_p
            end = MOVE_KEEP_END.get(bone)
            if end in idx:
                c = idx[end]
                pos_b = wp[:, p] + Rw.apply(v0)
                q_b = Rw * wq[b]
                q_b = min_rot_batch(Rw.apply(wp[:, c] - wp[:, b]), wp[:, c] - pos_b) * q_b
                out_q[b] = q_p.inv() * q_b
                out_q[c] = q_b.inv() * wq[c]                # the foot / hand keeps its turn
        after, _ = fk_world(names, parents, out_t, out_q)
        full = w > 0.99 * w.max()
        got = np.linalg.norm(after[full, b] - before[full], axis=1).mean() * CM_PER_UNIT
        want = float(np.linalg.norm([x, y, z]) * w.max())
        lines.append(f"{bone}: moved {x:+.0f} / {y:+.0f} / {z:+.0f} cm"
                     + (f" (reached {got:.0f} of {want:.0f} cm: the limb can't stretch)" if got < want - 1.0 else ""))
    return lines


def studio_mirror(name):
    """The other side's bone name (L <-> R), or None for a centre bone."""
    for a, b in (("LeftWing", "RightWing"), ("SkirtLBone", "SkirtRBone"), ("AnimObjectL", "AnimObjectR")):
        if name.startswith(a):
            return b + name[len(a):]
        if name.startswith(b):
            return a + name[len(b):]
    if " L " in name:
        return name.replace(" L ", " R ").replace("[L", "[R")
    if " R " in name:
        return name.replace(" R ", " L ").replace("[R", "[L")
    return None


def studio_apply(names, parents, out_t, out_q, rest_t, rest_q, offsets, ua_cancel=0.5, weight=None):
    """The Studio: offsets {bone name: [x, y, z]}, applied to the whole clip, in place.
    NPC COM: moves the whole body, cm along Skyrim's X (right) / Y (forward) / Z (up).
    Whole body (turn) (STUDIO_TURN): turns the whole body about the hips (the NPC COM bone), degrees, same axes as
    the bones below (the 3D preview's rings, request 2026-12-05).
    Any other bone: turns it, degrees about X (bend forward/back), Y (tilt sideways), Z (turn about the vertical),
    measured in the body's axes as they sit in the bone's parent (so a thigh turns about the hips' axes).
    The twist bones are recalculated afterwards, so the skin follows. weight: optional (frames,) 0-1, how much of
    the offset applies on each frame (a Studio time range with its fades). Returns one log line per changed bone."""
    T = len(out_t)
    w = None if weight is None else np.asarray(weight, float)[:T]
    idx = {n: i for i, n in enumerate(names)}
    rest_w = [None] * len(names)                       # rest-pose world rotation of every bone
    for i in range(len(names)):
        rest_w[i] = rest_q[i] if parents[i] < 0 else rest_w[parents[i]] * rest_q[i]
    lines, arms = [], False
    moves = {n[:-len(MOVE_SUFFIX)]: v for n, v in offsets.items() if n.endswith(MOVE_SUFFIX)}
    for name, v in offsets.items():
        turn = name == STUDIO_TURN
        if not turn and name not in idx:               # e.g. "plant" (plant_feet), not a bone
            continue
        if turn and STUDIO_POSITION not in idx:
            continue
        x, y, z = (float(c or 0.0) for c in v)
        if not (x or y or z):
            continue
        if turn:
            x, y, z = x * TURN_SIGN[0], y * TURN_SIGN[1], z * TURN_SIGN[2]
        b = idx[STUDIO_POSITION] if turn else idx[name]
        if name == STUDIO_POSITION:
            vec = np.array([x, y, z]) / CM_PER_UNIT
            out_t[:, b] += vec if w is None else w[:, None] * vec
            lines.append(f"{name}: moved {x:+.0f} / {y:+.0f} / {z:+.0f} cm")
            continue
        k = np.ones(len(out_q[b])) if w is None else w
        rx, ry, rz = (np.outer(k, ax) * np.radians(a) for ax, a in (([1, 0, 0], x), ([0, 1, 0], y), ([0, 0, 1], z)))
        O = R.from_rotvec(rz) * R.from_rotvec(ry) * R.from_rotvec(rx)
        pw = rest_w[parents[b]] if parents[b] >= 0 else R.identity()
        o_parent = pw.inv() * O * pw
        out_q[b] = o_parent * out_q[b]
        arms = arms or any(k in name for k in ("Clavicle", "UpperArm", "Forearm", "Hand"))
        lines.append(f"{name}: turned " + " / ".join(f"{float(c or 0):+.0f}" for c in v) + " deg")
    if moves:                                          # after the turns: a move puts the joint where it is shown
        lines += studio_move(names, parents, out_t, out_q, moves, weight)
        arms = arms or any(("UpperArm" in n or "Forearm" in n or "Hand" in n) and any(moves[n]) for n in moves)
    if arms:
        forearm_twist(rest_t, rest_q, idx, out_q)
        upperarm_twist(rest_t, rest_q, idx, out_q, ua_cancel)
    return lines


LEGS = {"L": ("NPC L Thigh [LThg]", "NPC L Calf [LClf]", "NPC L Foot [Lft ]"),
        "R": ("NPC R Thigh [RThg]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]")}


def plant_feet(names, parents, out_t, out_q, rest_t, rest_q, sides, weight=None):
    """The Studio's "Plant on the ground": each foot in `sides` ("L" / "R") is put flat on the floor at its rest
    height, held still where it stood on average (over the frames the weight is fully on), turned only about the
    vertical as it was; hip and knee bend to reach it (two-bone IK). For a far leg the video only half shows (an AI
    werewolf's far leg stuck out; request, 2026-12-04). weight: optional (frames,) 0-1 (a Studio range). In place.
    Returns one log line per foot."""
    T = len(out_t)
    w = np.ones(T) if weight is None else np.clip(np.asarray(weight, float)[:T], 0.0, 1.0)
    if w.max() <= 0:
        return []
    idx = {n: i for i, n in enumerate(names)}
    rest_wp, rest_wq = fk_world(names, parents, np.asarray(rest_t)[None, :len(names)],
                                [R.from_quat(rest_q[i].as_quat()[None]) for i in range(len(names))])
    lines = []
    for side in sides:
        th, ca, ft = LEGS.get(side, (None, None, None))
        if not all(n in idx for n in (th, ca, ft)):
            continue
        wp, wq = fk_world(names, parents, out_t, out_q)
        i_th, i_ca, i_ft = idx[th], idx[ca], idx[ft]
        Rr = R.from_quat(np.repeat(rest_wq[i_ft].as_quat(), T, 0))
        f = (wq[i_ft] * Rr.inv()).apply(np.tile([0.0, 1.0, 0.0], (T, 1)))
        yaw = np.arctan2(-f[:, 0], f[:, 1])
        flat = R.from_rotvec(np.outer(yaw, [0.0, 0.0, 1.0])) * Rr          # sole flat, the foot's own heading
        full = w > 0.99 * w.max()
        spot = wp[full, i_ft, :2].mean(0)
        goal = np.column_stack([np.repeat(spot[None], T, 0), np.full(T, rest_wp[0, i_ft, 2])])
        S, E, H = wp[:, i_th], wp[:, i_ca], wp[:, i_ft]
        Tg = H + w[:, None] * (goal - H)
        E2, H2 = two_bone_ik(S, E, H, Tg)
        r1 = min_rot_batch(E - S, E2 - S)
        q_th = r1 * wq[i_th]
        h_after = E2 + r1.apply(H - E)
        q_ca = min_rot_batch(h_after - E2, H2 - E2) * r1 * wq[i_ca]
        rel = (wq[i_ft].inv() * flat).as_rotvec()                           # ease the sole flat with the weight
        q_ft = wq[i_ft] * R.from_rotvec(rel * w[:, None])
        out_q[i_th] = wq[parents[i_th]].inv() * q_th
        out_q[i_ca] = q_th.inv() * q_ca
        out_q[i_ft] = q_ca.inv() * q_ft
        moved = np.linalg.norm(Tg - H, axis=1).max() * CM_PER_UNIT
        lines.append(f"{side} foot planted on the ground in {int((w > 0).sum())} frames (moved up to {moved:.0f} cm)")
    return lines


def check(names, parents, out_t, out_q, fps):
    F = out_t.shape[0]
    worst = (0, None, None)
    for b, q in enumerate(out_q):
        qq = q.as_quat()
        d = np.degrees(2 * np.arccos(np.clip(np.abs(np.sum(qq[1:] * qq[:-1], 1)), 0, 1)))
        if d.max() > worst[0]:
            worst = (float(d.max()), names[b], int(d.argmax()) + 1)
    wp, _ = fk_world(names, parents, out_t, out_q)
    idx = {n: i for i, n in enumerate(names)}
    feet = [idx[f] for f in FEET if f in idx]
    return dict(max_step_deg=worst[0], max_step_bone=worst[1], max_step_frame=worst[2],
                max_step_deg_per_s=worst[0] * fps,
                lowest_foot_z=(float(wp[:, feet, 2].min()), float(wp[:, feet, 2].max())),
                head_z=(float(wp[:, idx["NPC Head [Head]"], 2].min()), float(wp[:, idx["NPC Head [Head]"], 2].max())))


def write_anim(out_xml, out_t, out_q, fps, annotations=None):
    """annotations: optional [(time s, text)] events (e.g. FootLeft / FootRight, copied from the game's animation)."""
    class A:
        pass
    a = A()
    a.annotations = annotations or []
    F = out_t.shape[0]
    a.duration = (F - 1) / fps
    nt = len(out_q)
    human = nt in (N_TRACKS, N_TRACKS_FULL)      # XPMSSE: 4 float tracks (slots 4-7); beast skeletons have none
    a.num_tracks, a.num_float_tracks = nt, (4 if human else 0)
    a.float_slots = [4, 5, 6, 7] if human else []
    a.skeleton_name = "NPC Root [Root]"
    quats = [q.as_quat() for q in out_q]
    frames = []
    for f in range(F):
        frames.append([(tuple(out_t[f, b]), tuple(quats[b][f]), (1.0, 1.0, 1.0)) for b in range(nt)])
    hkanim.write_interleaved(a, frames, [[1.0, 1.0, 1.0, 1.0]] * F if human else [], out_xml)


DRAW = ["NPC Pelvis [Pelv]", "NPC L Thigh [LThg]", "NPC L Calf [LClf]", "NPC L Foot [Lft ]", "NPC L Toe0 [LToe]",
        "NPC R Thigh [RThg]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]", "NPC R Toe0 [RToe]", "NPC Spine [Spn0]",
        "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]", "NPC Neck [Neck]", "NPC Head [Head]", "NPC L Clavicle [LClv]",
        "NPC L UpperArm [LUar]", "NPC L Forearm [LLar]", "NPC L Hand [LHnd]", "NPC R Clavicle [RClv]",
        "NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]", "NPC L Finger20 [LF20]",
        "NPC R Finger20 [RF20]", "NPC COM [COM ]"]


def preview(path, names, parents, out_t, out_q, fps, video=None):
    import cv2
    wp, _ = fk_world(names, parents, out_t, out_q)
    idx = {n: i for i, n in enumerate(names)}
    H, Wd, s = 600, 300, 3.6       # px per Skyrim unit
    cap = cv2.VideoCapture(video) if video else None
    vfps = cap.get(cv2.CAP_PROP_FPS) if cap else 0
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (Wd * 2 + (400 if cap else 0), H))
    vid_frame = None
    for f in range(out_t.shape[0]):
        panels = []
        for view, (ax, sign) in (("front", (0, -1)), ("side", (1, 1))):   # front: looking at the face (+X on left)
            img = np.full((H, Wd, 3), 30, np.uint8)
            cv2.line(img, (0, H - 40), (Wd, H - 40), (80, 80, 80), 1)
            def pt(b):
                p = wp[f, idx[b]]
                return int(Wd / 2 + sign * p[ax] * s), int(H - 40 - p[2] * s)
            for b in DRAW:
                pb = parents[idx[b]]
                if pb >= 0 and names[pb] in DRAW and names[pb] != "NPC COM [COM ]":
                    # OpenCV colours are BGR: left = orange, right = blue
                    col = (90, 160, 255) if " L " in b else (255, 160, 90) if " R " in b else (230, 230, 230)
                    cv2.line(img, pt(names[pb]), pt(b), col, 2)
            cv2.putText(img, view, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
            panels.append(img)
        if cap:
            want = int(round(f / fps * vfps))
            cap.set(cv2.CAP_PROP_POS_FRAMES, want)
            ok, fr = cap.read()
            if ok:
                vid_frame = cv2.resize(fr, (400, int(fr.shape[0] * 400 / fr.shape[1])))[:H]
            pad = np.zeros((H, 400, 3), np.uint8)
            if vid_frame is not None:
                pad[:vid_frame.shape[0]] = vid_frame
            panels.insert(0, pad)
        frame = np.hstack(panels)
        cv2.putText(frame, f"{f}/{out_t.shape[0] - 1}  L=orange R=blue", (8, H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (200, 200, 200), 1)
        vw.write(frame)
    vw.release()


def preview_group(path, names, parents, actors, fps, video=None):
    """Preview of a multi-person scene: every actor in one world. actors: list of (out_t, out_q, label).
    Panels: the source video, front (camera view) and top-down (spacing, crossing). Colours per actor."""
    import cv2
    idx = {n: i for i, n in enumerate(names)}
    fks = [fk_world(names, parents, t, q) for t, q, _ in actors]
    wps = [w for w, _ in fks]
    com = idx["NPC COM [COM ]"]
    fwds = [wq[com].apply([0, 1.0, 0]) for _, wq in fks]
    allp = np.concatenate([w.reshape(-1, 3) for w in wps])
    lo, hi = allp.min(0) - 15, allp.max(0) + 15
    H, Wd = 560, 420
    s = min((Wd - 20) / max(hi[0] - lo[0], hi[1] - lo[1], 1), (H - 60) / max(hi[2] - lo[2], 1))
    cols = [(255, 200, 80), (110, 110, 255), (120, 230, 120), (230, 120, 230)]       # BGR per actor
    cap = cv2.VideoCapture(video) if video else None
    vfps = cap.get(cv2.CAP_PROP_FPS) if cap else 0
    vw_w = 0
    vid_frame = None
    if cap:
        ok, fr0 = cap.read()
        vw_w = int(fr0.shape[1] * H / fr0.shape[0]) if ok else 0
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (vw_w + Wd * 2, H))
    F = min(w.shape[0] for w in wps)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    for f in range(F):
        front = np.full((H, Wd, 3), 30, np.uint8)
        top = np.full((H, Wd, 3), 30, np.uint8)
        cv2.line(front, (0, H - 40), (Wd, H - 40), (80, 80, 80), 1)
        for a, (wp, (_, _, label)) in enumerate(zip(wps, actors)):
            col = cols[a % len(cols)]
            def pf(b):   # front: looking from the camera (+Y) toward -Y, so +X is on the left
                p = wp[f, idx[b]]
                return int(Wd / 2 - (p[0] - cx) * s), int(H - 40 - (p[2] - lo[2]) * s)
            def pt(b):   # top: camera at the bottom of the panel
                p = wp[f, idx[b]]
                return int(Wd / 2 - (p[0] - cx) * s), int(H / 2 + (p[1] - cy) * s)
            for b in DRAW:
                pb = parents[idx[b]]
                if pb >= 0 and names[pb] in DRAW and names[pb] != "NPC COM [COM ]":
                    cv2.line(front, pf(names[pb]), pf(b), col, 2)
                    cv2.line(top, pt(names[pb]), pt(b), col, 2)
            hx, hy = pf("NPC Head [Head]")
            cv2.putText(front, label, (hx - 20, max(14, hy - 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
            # facing arrow on the top view (pelvis forward)
            c0 = pt("NPC COM [COM ]")
            fv = fwds[a][f]
            cv2.circle(top, c0, 5, col, -1)
            cv2.arrowedLine(top, c0, (int(c0[0] - fv[0] * 30), int(c0[1] + fv[1] * 30)), col, 2, tipLength=0.35)
        cv2.putText(front, "front (camera view)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
        cv2.putText(top, "top (camera at bottom)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)
        panels = [front, top]
        if cap:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(f / fps * vfps)))
            ok, fr = cap.read()
            if ok:
                vid_frame = cv2.resize(fr, (vw_w, H))
            panels.insert(0, vid_frame if vid_frame is not None else np.zeros((H, vw_w, 3), np.uint8))
        frame = np.hstack(panels)
        cv2.putText(frame, f"{f}/{F - 1}", (8, H - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        vw.write(frame)
    vw.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pkl")
    ap.add_argument("skeleton")
    ap.add_argument("out_xml")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--preview")
    ap.add_argument("--video")
    ap.add_argument("--loop-blend", type=float, default=0.0, help="seconds at the end eased into frame 0")
    ap.add_argument("--no-foot-lock", action="store_true", help="pin the pelvis horizontally instead")
    ap.add_argument("--hands", help="FAH fah-video results .pkl for the same clip (fingers)")
    ap.add_argument("--person", type=int, help="which person in a multi-person clip (their FAB track id; see people_in)")
    ap.add_argument("--body", choices=sorted(BODY_PRESETS), default="male",
                    help="body preset (shoulder line); export once per body and ship in OAR's male/ and female/")
    ap.add_argument("--level", choices=LEVEL_MODES, default="auto",
                    help="which way is up: auto (flat feet, else the camera), camera (as filmed), upright (flat "
                         "feet, else the chest made upright)")
    a = ap.parse_args()
    names, parents, out_t, out_q, info = retarget(a.pkl, a.skeleton, a.fps, a.loop_blend, not a.no_foot_lock,
                                                  hands_pkl=a.hands, body=a.body, person=a.person, level=a.level)
    for k, v in info.items():
        if isinstance(v, dict):
            print(f"{k}:")
            for kk, vv in v.items():
                print(f"    {kk:28s} {vv:.3f}" if isinstance(vv, float) else f"    {kk:28s} {vv}")
        else:
            print(f"{k}: {v}")
    for k, v in check(names, parents, out_t, out_q, a.fps).items():
        print(f"{k}: {v}")
    write_anim(a.out_xml, out_t, out_q, a.fps)
    print("wrote", a.out_xml)
    if a.preview:
        preview(a.preview, names, parents, out_t, out_q, a.fps, a.video)
        print("wrote", a.preview)


if __name__ == "__main__":
    main()
