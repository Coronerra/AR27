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
import os
import pickle
import sys

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hkanim  # noqa: E402

N_TRACKS = 99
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


# ---------------- inputs ----------------
def load_skeleton_rest(path):
    import xml.etree.ElementTree as ET
    names, parents = hkanim.load_skeleton(path)
    root = ET.parse(path).getroot()
    sk = next(o for o in root.iter("hkobject") if o.get("class") == "hkaSkeleton")
    txt = next(p for p in sk.findall("hkparam") if p.get("name") == "referencePose").text
    rows = [ln.strip() for ln in txt.strip().splitlines() if ln.strip()]
    t, q = [], []
    for ln in rows[:N_TRACKS]:
        parts = [list(map(float, g.split())) for g in ln.strip("()").split(")(")]
        t.append(parts[0])
        q.append(parts[1])
    return names[:N_TRACKS], parents[:N_TRACKS], np.array(t), R.from_quat(np.array(q))


def load_smpl_rest_joints():
    sys.path.insert(0, FAB_REPO)
    from bench.body_models import load_smpl_pkl
    smpl_dir = os.path.join(os.environ.get("FAB_HOME", os.path.expanduser("~/.cache/fab")), "body_models", "smpl")
    m = load_smpl_pkl(os.path.join(smpl_dir, "SMPL_NEUTRAL.pkl"))
    return np.asarray(m["J_regressor"] @ m["v_template"], float)  # (24, 3), T-pose, metres


def load_fab(path):
    with open(path, "rb") as f:
        r = pickle.load(f)
    poses, contacts, cam_t = [], [], []
    for fr in r["frames"]:
        people = fr["people"]
        if not people:
            raise SystemExit("a frame has no person; Phase 1 needs one person tracked in every frame")
        p = min(people, key=lambda q: q.get("track", 0))
        poses.append(p.get("smpl_pose_smoothed", p["smpl_pose"]))
        contacts.append(p.get("contact_video", p.get("contact", np.zeros(16))))
        cam_t.append(p.get("cam_t_smoothed", p.get("cam_t", np.zeros(3))))
    return np.array(poses).reshape(-1, 24, 3), float(r["fps"]), np.array(contacts), np.array(cam_t)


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


def foot_lock_offsets(wp, contact, idx, smooth_sigma=1.5):
    """Horizontal COM offset per frame that keeps planted feet where they landed.
    Each foot gets an anchor when it becomes planted (its position at that frame, with the offset so far);
    while planted it pulls the body so that it stays on its anchor; contact-weighted mean over planted feet.
    No foot planted: hold the last offset. A light Gaussian smooth removes contact-edge steps."""
    T = wp.shape[0]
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


def airborne_lift(dz_snap, cam_t, contact, cam_to_world, max_lift=60.0):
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
    k = np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2)
    k /= k.sum()
    w = np.convolve(np.pad(w, 4, mode="edge"), k, mode="valid")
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
        S, E, H = wp[:, idx[ua]], wp[:, idx[fa]], wp[:, idx[hd]]
        Tg = H + w[:, None] * (wp[:, head] + off - H)
        E2, H2 = two_bone_ik(S, E, H, Tg)
        r1 = min_rot_batch(E - S, E2 - S)                       # swing the upper arm
        q_ua = r1 * wq[idx[ua]]
        h_after = E2 + r1.apply(H - E)
        r2 = min_rot_batch(h_after - E2, H2 - E2)               # then the forearm
        q_fa = r2 * r1 * wq[idx[fa]]
        loc_q[idx[ua]] = wq[parents[idx[ua]]].inv() * q_ua
        loc_q[idx[fa]] = q_ua.inv() * q_fa
        loc_q[idx[hd]] = q_fa.inv() * wq[idx[hd]]                # hand keeps its world orientation
        report[side] = (float(w.max()), int((w > 0.5).sum()))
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


def load_fah_fingers(path, T):
    """Per side: (T, 5, 3, 3) finger segment directions in FAH palm coordinates, and a (T,) seen mask.
    Gaps are filled by linear interpolation between seen frames (nearest at the ends), then a light smooth."""
    with open(path, "rb") as f:
        r = pickle.load(f)
    frames = r["frames"]
    if len(frames) != T:
        raise SystemExit(f"FAH has {len(frames)} frames, FAB has {T}: run both on the same clip")
    out = {}
    for side, want_right in (("R", True), ("L", False)):
        d = np.full((T, 5, 3, 3), np.nan)
        palms = np.full((T, 3, 3), np.nan)                           # palm frame in camera coordinates
        for t, fr in enumerate(frames):
            hands = [h for h in fr["pred"] if bool(h.get("is_right")) == want_right and not h.get("filled")]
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
        if seen.sum() == 0:
            out[side] = (None, seen, None)
            continue
        palm_rot = palms                     # raw (T,3,3) with NaN where unseen; filtered in apply_fingers
        tt = np.arange(T)
        flat = d.reshape(T, -1)
        for c in range(flat.shape[1]):
            flat[:, c] = np.interp(tt, tt[seen], flat[seen, c])
        k = np.exp(-0.5 * (np.arange(-3, 4) / 1.0) ** 2)
        k /= k.sum()
        flat = np.stack([np.convolve(np.pad(flat[:, c], 3, mode="edge"), k, mode="valid") for c in range(flat.shape[1])], 1)
        d = flat.reshape(T, 5, 3, 3)
        out[side] = (d / np.linalg.norm(d, axis=-1, keepdims=True), seen, palm_rot)
    return out


def apply_fingers(names, parents, loc_t, loc_q, rest_t, rest_q, idx, fingers, cam_to_world=None, hinge_max_deg=110.0):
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
                k1 = np.exp(-0.5 * (np.arange(-3, 4) / 1.0) ** 2)
                k1 /= k1.sum()
                fq = np.stack([np.convolve(np.pad(fq[:, c], 3, mode="edge"), k1, mode="valid") for c in range(4)], 1)
                fah_q = R.from_quat(fq / np.linalg.norm(fq, axis=1, keepdims=True))
                # 3. soft guard on what is left: full FAH within 60 deg of FAB, fading to FAB by 100 deg
                delta = old.inv() * fah_q
                change = np.degrees(delta.magnitude())
                w_raw = np.clip((100.0 - change) / 40.0, 0, 1)
                k = np.exp(-0.5 * (np.arange(-4, 5) / 2.0) ** 2)
                k /= k.sum()
                w = np.convolve(np.pad(w_raw, 4, mode="edge"), k, mode="valid")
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


def retarget(pkl, skel_xml, fps_out=30.0, loop_blend=0.0, foot_lock=True, airborne=True, hand_ik=True,
             hands_pkl=None, shoulder_lift=True, hand_orient=True, body="male", ua_twist=True, tweaks=None):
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
        if child is None:
            A[bn] = R.identity()
        else:
            d_sk = rest_wp[idx[child]] - rest_wp[idx[bn]]
            d_smpl = M @ (Js[jc] - Js[j])
            A[bn] = min_rot(d_sk, d_smpl)

    # SMPL world rotations -> Skyrim world deltas
    pose, fps_in, contact, cam_t = load_fab(pkl)
    T = len(pose)
    W = fk_rot([R.from_rotvec(pose[:, j]) for j in range(24)])
    Pm, Mt = R.from_matrix(P), R.from_matrix(M.T)
    D = [Pm * W[j] * Mt for j in range(24)]
    # clip-wide correction C, part 1: level. Planted feet (heel AND toe static contact) must be flat, so the
    # mean sole "up" of the retargeted feet, weighted by contact confidence, is turned to +Z. Fallback: chest up.
    ups, wts = [], []
    for bn, (j, heel, toe) in FOOT_FLAT.items():
        w = np.minimum(contact[:, heel], contact[:, toe])
        ups.append(D[j].apply([0, 0, 1]) * w[:, None])   # SMPL rest has flat feet: D_j alone (not D_j*A)
        wts.append(w)
    wsum = float(np.sum(wts))
    if wsum > 3.0:
        up = np.sum(ups, axis=(0, 1)) / wsum
        level_src = f"planted feet (weight {wsum:.1f} foot-frames)"
    else:
        up = (D[9].apply([0, 0, 1])).mean(0)
        level_src = "chest (too few planted-foot frames)"
    C1 = min_rot(up, np.array([0, 0, 1.0]))
    fwd = (C1 * D[0]).apply([0, 1, 0]).mean(0)
    fwd[2] = 0
    C2 = min_rot(fwd, np.array([0, 1.0, 0]))
    C = C2 * C1
    D = [C * d for d in D]

    # target world rotations, then locals (in hierarchy order: parents come first in the bone list)
    wq = [None] * B
    loc_q = [None] * B
    for b in range(B):
        pb, bn = parents[b], names[b]
        if bn in MAP:
            j = MAP[bn][0]
            wq[b] = D[j] * A[bn] * R.from_quat(np.repeat(rest_wq[b].as_quat()[None], T, 0))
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
    lock_xy = foot_lock_offsets(wp, contact, idx) if foot_lock else np.zeros((T, 2))
    loc_t[:, idx["NPC COM [COM ]"], :2] += lock_xy
    wp, _ = fk_world(names, parents, loc_t, loc_q)
    feet = [idx[f] for f in FEET]
    rest_min = rest_wp[feet, 2].min()
    dz = rest_min - wp[:, feet, 2].min(1)
    lift, air_w = airborne_lift(dz, cam_t, contact, C * Pm) if airborne else (np.zeros(T), np.zeros(T))
    dz = dz + lift
    loc_t[:, idx["NPC COM [COM ]"], 2] += dz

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
        finger_report = apply_fingers(names, parents, loc_t, loc_q, rest_t, rest_q, idx, load_fah_fingers(hands_pkl, T),
                                      hinge_max_deg=preset["hinge_max_deg"],
                                      cam_to_world=(C * Pm) if hand_orient else None)

    # forearm twist bones (after IK, which changes the wrist relative to the forearm): share of the hand's twist
    # about the forearm axis, by the twist bone's position along the forearm
    twist_report = {}
    for tb, (fa, hd) in TWIST.items():
        axis = rest_t[idx[hd]] / np.linalg.norm(rest_t[idx[hd]])           # hand offset in forearm space
        ang = swing_twist_angle(loc_q[idx[hd]], axis)
        frac = float(np.clip(np.dot(rest_t[idx[tb]], axis) / np.linalg.norm(rest_t[idx[hd]]), 0, 1))
        rest_tw = R.from_quat(np.repeat(rest_q[idx[tb]].as_quat()[None], T, 0))
        loc_q[idx[tb]] = R.from_rotvec(np.outer(ang * frac, axis)) * rest_tw
        twist_report[tb] = frac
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
                loop_blend_frames=int(round(loop_blend * fps_out)),
                foot_lock_range=tuple(float(v) for v in np.ptp(lock_xy, 0).round(1)),
                airborne_frames=[int(i) for i in np.where(air_w > 0.5)[0]],
                max_lift=float(lift.max().round(1)),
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
    feet = [idx[f] for f in FEET]
    return dict(max_step_deg=worst[0], max_step_bone=worst[1], max_step_frame=worst[2],
                max_step_deg_per_s=worst[0] * fps,
                lowest_foot_z=(float(wp[:, feet, 2].min()), float(wp[:, feet, 2].max())),
                head_z=(float(wp[:, idx["NPC Head [Head]"], 2].min()), float(wp[:, idx["NPC Head [Head]"], 2].max())))


def write_anim(out_xml, out_t, out_q, fps):
    class A:
        pass
    a = A()
    F = out_t.shape[0]
    a.duration = (F - 1) / fps
    a.num_tracks, a.num_float_tracks = N_TRACKS, 4
    a.float_slots = [4, 5, 6, 7]
    a.skeleton_name = "NPC Root [Root]"
    quats = [q.as_quat() for q in out_q]
    frames = []
    for f in range(F):
        frames.append([(tuple(out_t[f, b]), tuple(quats[b][f]), (1.0, 1.0, 1.0)) for b in range(N_TRACKS)])
    hkanim.write_interleaved(a, frames, [[1.0, 1.0, 1.0, 1.0]] * F, out_xml)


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
    ap.add_argument("--body", choices=sorted(BODY_PRESETS), default="male",
                    help="body preset (shoulder line); export once per body and ship in OAR's male/ and female/")
    a = ap.parse_args()
    names, parents, out_t, out_q, info = retarget(a.pkl, a.skeleton, a.fps, a.loop_blend, not a.no_foot_lock,
                                                  hands_pkl=a.hands, body=a.body)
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
