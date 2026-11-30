"""Second angle: merge two FAB trackings of the same scene, filmed (or generated) from two camera angles, into one.

One camera has to guess what it can't see: limbs hidden behind a body, and how far each person is from the camera.
A second view sees those from the side. This module lines the two views up and merges them per person, per joint,
per frame, trusting each view where it sees best. The result is a body.pkl in view A's camera and format, so the
rest of the pipeline (FAH hands on video A, retarget, OStim pack) runs on it unchanged.

Steps:
  1. time    the views may start at different moments: the lag (up to MAX_LAG_S) that best matches each person's
             joint speeds (local joint rotations don't depend on the camera, so they can be compared directly).
  2. camera  where camera B is relative to camera A: the rotation from each person's body facing (root orientation)
             in both views, robustly averaged over every person and frame; then the offset from their positions.
  3. merge   - local joint rotations (everything but the root): a weighted blend per joint and frame. A joint's
               weight in a view is FAB's P(visible) of the body part it moves (an elbow rotation moves the wrist,
               so the wrist's visibility counts), much lower on frames where that view lost the person.
             - body facing: view A's and view B's (turned into camera A) blended by how well each sees the torso.
             - position: each view is sure about left/right and up/down in its own picture but guesses depth, so
               each position is weighted per direction (a camera's depth counts DEPTH_VAR / SIDE_VAR times less).
  4. report  how well the two views agree (facing, position, limb angles where both see the limb). A generated
             second angle invents what the original hid; when the views disagree a lot, the merge is only as good
             as the invention, and the log says so.
FAB's own fab-multiview (triangulation) needs calibrated cameras; generated clips have no calibration, so this merge
works on rotations, which tolerates a camera position that is only approximately known.
"""
import copy
import pickle

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

import retarget as rt

MAX_LAG_S = 1.5
SIDE_VAR = 0.03 ** 2        # m^2: a camera's position error across its picture
DEPTH_VAR = 0.30 ** 2       # m^2: ... and along its line of sight
UNSEEN = 0.15               # weight factor on frames where a view lost the person (filled in)
W_MIN = 0.03
AGREE_LIMB_DEG = 20.0       # median limb disagreement above this = the views don't agree well
AGREE_FACING_DEG = 20.0
# SMPL joint -> the LSP joint (FAB joints2d_h36m14 / keypoint_visibility 70..83) its rotation moves
# LSP: 0 R ankle, 1 R knee, 2 R hip, 3 L hip, 4 L knee, 5 L ankle, 6 R wrist, 7 R elbow, 8 R shoulder,
#      9 L shoulder, 10 L elbow, 11 L wrist, 12 neck, 13 head top
MOVES = {1: 4, 2: 1, 4: 5, 5: 0, 7: 5, 8: 0, 10: 5, 11: 0, 13: 9, 14: 8, 16: 10, 17: 7, 18: 11, 19: 6,
         20: 11, 21: 6, 22: 11, 23: 6, 12: 13, 15: 13}
TORSO = [2, 3, 8, 9, 12]
LIMBS = {"arms": [16, 17, 18, 19], "legs": [1, 2, 4, 5]}


def _rots(poses):
    """(T, 24, 3) axis-angle -> list of 24 Rotation stacks."""
    return [R.from_rotvec(poses[:, j]) for j in range(24)]


def _speed(poses):
    """Joint speed signal (sum of local rotation change per frame, joints 1-21): camera independent."""
    rs = _rots(poses)
    s = np.zeros(len(poses))
    for j in range(1, 22):
        s[1:] += (rs[j][1:] * rs[j][:-1].inv()).magnitude()
    s[0] = s[1] if len(s) > 1 else 0.0
    return s


def find_lag(speeds_a, speeds_b, fps_a, fps_b):
    """Seconds to add to a view-A time to get the matching view-B time (best summed correlation over people)."""
    ta = [np.arange(len(sa)) / fps_a for sa in speeds_a]
    best, best_c = 0.0, -np.inf
    for lag in np.arange(-MAX_LAG_S, MAX_LAG_S + 1e-9, 1.0 / fps_a):
        c, n = 0.0, 0
        for sa, sb, t in zip(speeds_a, speeds_b, ta):
            tb = (t + lag) * fps_b
            ok = (tb >= 0) & (tb <= len(sb) - 1)
            if ok.sum() < 0.5 * len(t):
                continue
            x, y = sa[ok], np.interp(tb[ok], np.arange(len(sb)), sb)
            x, y = x - x.mean(), y - y.mean()
            d = np.sqrt((x * x).sum() * (y * y).sum())
            if d > 0:
                c += (x * y).sum() / d
                n += 1
        if n and c / n > best_c:
            best, best_c = lag, c / n
    return float(best), float(best_c)


def _resample_b(view, lag, fps_a, fps_b, T):
    """View B's arrays at view A's frame times: (poses (T,24,3), cam (T,3), seen (T,), vis (T,14), valid (T,))."""
    poses, cam, meta = view["poses"], view["cam"], view["meta"]
    Tb = len(poses)
    tb = (np.arange(T) / fps_a + lag) * fps_b
    valid = (tb >= 0) & (tb <= Tb - 1)
    tc = np.clip(tb, 0, Tb - 1)
    out = np.zeros((T, 24, 3))
    idx = np.arange(Tb)
    for j in range(24):
        out[:, j] = Slerp(idx, R.from_rotvec(poses[:, j]))(tc).as_rotvec() if Tb > 1 else poses[0, j]
    c = np.stack([np.interp(tc, idx, cam[:, k]) for k in range(3)], 1)
    near = np.clip(np.round(tc).astype(int), 0, Tb - 1)
    return out, c, meta["seen"][near] & valid, meta["vis14"][near], valid


def _joint_weights(seen, vis14):
    """(T, 24) weight of each SMPL joint's rotation in one view."""
    T = len(seen)
    w = np.ones((T, 24))
    for j, k in MOVES.items():
        w[:, j] = vis14[:, k]
    w = np.maximum(w, W_MIN)
    w[~seen] *= UNSEEN
    return w


def _robust_mean_rot(rs, iters=3, cut_deg=30.0):
    keep = np.ones(len(rs), bool)
    m = rs.mean()
    for _ in range(iters):
        dev = np.degrees((rs * m.inv()).magnitude())
        keep = dev < max(cut_deg, np.percentile(dev, 50))
        if keep.sum() < 5:
            break
        m = rs[keep].mean()
    dev = np.degrees((rs * m.inv()).magnitude())
    return m, float(np.median(dev))


def fuse(pkl_a, pkl_b, pairs, out_pkl, log=print, labels=None):
    """pairs: {view-A person id: view-B person id}. Writes out_pkl (view A's body.pkl with each paired person's
    pose and position replaced by the merge). labels: ({A id: number in the picture}, {B id: number}) for the log.
    Returns a report dict (lag, camera angle, agreement per person)."""
    la, lb = labels or ({}, {})
    va, vb = {}, {}
    for a, b in pairs.items():
        pa, fps_a, _, ca, ma = rt.load_fab(pkl_a, person=a, min_visible=0.0)
        pb, fps_b, _, cb, mb = rt.load_fab(pkl_b, person=b, min_visible=0.0)
        va[a] = dict(poses=pa, cam=ca, meta=ma)
        vb[a] = dict(poses=pb, cam=cb, meta=mb)
    T = len(next(iter(va.values()))["poses"])

    # 1 time
    lag, corr = find_lag([_speed(va[a]["poses"]) for a in pairs], [_speed(vb[a]["poses"]) for a in pairs],
                         fps_a, fps_b)
    log(f"second angle: time offset {lag:+.2f} s (motion match {corr:.2f})")
    rb = {a: _resample_b(vb[a], lag, fps_a, fps_b, T) for a in pairs}

    # 2 camera: rotation from body facing, offset from positions
    rel, wts = [], []
    for a in pairs:
        both = va[a]["meta"]["seen"] & rb[a][2]
        if both.sum() == 0:
            continue
        ra, rbb = R.from_rotvec(va[a]["poses"][both, 0]), R.from_rotvec(rb[a][0][both, 0])
        rel.append(ra * rbb.inv())
    if not rel:
        raise ValueError("The two videos never show the same person at the same time; check the matching.")
    rel = R.concatenate(rel)
    R_ab, facing_dev = _robust_mean_rot(rel)
    angle = float(np.degrees(R_ab.magnitude()))
    offs = []
    for a in pairs:
        both = va[a]["meta"]["seen"] & rb[a][2]
        offs.append(va[a]["cam"][both] - R_ab.apply(rb[a][1][both]))
    t_ab = np.median(np.concatenate(offs), 0)
    log(f"second angle: camera B is {angle:.0f} deg from camera A (facing agreement: median {facing_dev:.0f} deg)")

    # 3 merge
    Rm = R_ab.as_matrix()
    cov_a = np.diag([SIDE_VAR, SIDE_VAR, DEPTH_VAR])
    cov_b = Rm @ cov_a @ Rm.T
    fused, report = {}, {"lag_s": lag, "motion_match": corr, "camera_deg": angle, "facing_dev_deg": facing_dev,
                         "people": {}}
    for a in pairs:
        A, (pb, cbm, seen_b, vis_b, valid_b) = va[a], rb[a]
        wa = _joint_weights(A["meta"]["seen"], A["meta"]["vis14"])
        wb = _joint_weights(seen_b, vis_b)
        wb[~valid_b] = 0.0
        alpha = wb / (wa + wb)                                     # (T, 24): share of view B
        poses = A["poses"].copy()
        for j in range(1, 24):
            qa, qb = R.from_rotvec(A["poses"][:, j]), R.from_rotvec(pb[:, j])
            poses[:, j] = (qa * R.from_rotvec((qa.inv() * qb).as_rotvec() * alpha[:, j, None])).as_rotvec()
        ta, tb_ = wa[:, TORSO].mean(1), wb[:, TORSO].mean(1)
        ar = tb_ / (ta + tb_)
        qa, qb = R.from_rotvec(A["poses"][:, 0]), R_ab * R.from_rotvec(pb[:, 0])
        poses[:, 0] = (qa * R.from_rotvec((qa.inv() * qb).as_rotvec() * ar[:, None])).as_rotvec()
        pa_, pb_ = A["cam"], R_ab.apply(cbm) + t_ab
        cam = np.zeros_like(pa_)
        for t in range(T):
            ka = 1.0 if A["meta"]["seen"][t] else 1.0 / UNSEEN
            if not valid_b[t]:
                cam[t] = pa_[t]
                continue
            kb = 1.0 if seen_b[t] else 1.0 / UNSEEN
            ia, ib = np.linalg.inv(cov_a * ka), np.linalg.inv(cov_b * kb)
            cam[t] = np.linalg.solve(ia + ib, ia @ pa_[t] + ib @ pb_[t])
        fused[a] = (poses, cam)
        # 4 agreement: limbs where both views see them well
        lim = {}
        for name, js in LIMBS.items():
            d = []
            for j in js:
                ok = (wa[:, j] > 0.6) & (wb[:, j] > 0.6)
                if ok.any():
                    d.append(np.degrees((R.from_rotvec(A["poses"][ok, j]).inv()
                                         * R.from_rotvec(pb[ok, j])).magnitude()))
            lim[name] = float(np.median(np.concatenate(d))) if d else None
        both = A["meta"]["seen"] & seen_b
        pos = float(np.median(np.linalg.norm(pa_[both] - pb_[both], axis=1))) if both.any() else None
        filled = float((alpha[:, [16, 17, 18, 19, 1, 2, 4, 5]] > 0.5).mean())
        report["people"][a] = dict(limbs_deg=lim, pos_m=pos, from_b=filled, b_person=pairs[a])
        txt = ", ".join(f"{k} {v:.0f} deg" for k, v in lim.items() if v is not None) or "no limb seen well in both"
        log(f"second angle: person {la.get(a, a)} (second video {lb.get(pairs[a], pairs[a])}): limbs differ {txt}; "
            f"positions "
            f"{'n/a' if pos is None else f'{pos * 100:.0f} cm'} apart; {filled:.0%} of limb poses from view B")
    worst = max([v for p in report["people"].values() for v in p["limbs_deg"].values() if v is not None] or [0])
    report["agree"] = worst <= AGREE_LIMB_DEG and facing_dev <= AGREE_FACING_DEG and corr > 0.3
    if not report["agree"]:
        log("WARNING: the two views don't agree well (limbs, facing or timing). A generated second angle invents "
            "what the original hid; the merge is only as good as that. Check the preview carefully.")
    _write(pkl_a, out_pkl, fused, report)
    return report


def _write(pkl_a, out_pkl, fused, report):
    with open(pkl_a, "rb") as f:
        r = pickle.load(f)
    frames = r["frames"]
    groups = {p["id"]: set(p["tracks"]) for p in rt.people_in(frames)}
    for a, (poses, cam) in fused.items():
        want = groups.get(a, {a})
        have = [t for t, fr in enumerate(frames) if any(int(p.get("track", 0)) in want for p in fr["people"])]
        for t, fr in enumerate(frames):
            mine = [p for p in fr["people"] if int(p.get("track", 0)) in want]
            if mine:
                base = max(mine, key=lambda q: q.get("det_score", 0.0))
            else:
                near = min(have, key=lambda s: abs(s - t))
                base = max((p for p in frames[near]["people"] if int(p.get("track", 0)) in want),
                           key=lambda q: q.get("det_score", 0.0))
            d = {k: v for k, v in base.items()}
            d["track"] = a
            d["smpl_pose"] = d["smpl_pose_smoothed"] = poses[t].reshape(-1).astype(np.float32)
            d["cam_t"] = d["cam_t_smoothed"] = cam[t].astype(np.float32)
            fr["people"] = [p for p in fr["people"] if int(p.get("track", 0)) not in want] + [d]
    r["fused"] = report
    with open(out_pkl, "wb") as f:
        pickle.dump(r, f)
