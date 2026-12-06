"""Combat movesets (MCO / BFCO), a request from AR27 users: turn swings from a video into the attack files of the
two Skyrim combat frameworks. Formats decoded 2026-12-06 from real files (docs/MCO-BFCO.md): one .hkx per swing in
an OAR folder, with timed events (the hit, the combo window, recovery, which attack the next press plays) and root
motion (how far the character steps).

Phase C0 (docs/PLAN-COMBAT.md): the functions here are used by work/c0 to make one test swing; the Combat moveset
tab (C1) calls the same ones from pipeline.py."""
import numpy as np

HAND = {"R": "NPC R Hand [RHnd]", "L": "NPC L Hand [LHnd]"}
COM = "NPC COM [COM ]"

# what a file is called: (framework, kind) -> name pattern; kind: light | power | sprint | jump
NAMES = {
    ("mco", "light"): "mco_attack{n}.hkx",
    ("mco", "power"): "mco_powerattack{n}.hkx",
    ("bfco", "light"): "BFCO_Attack{n}.hkx",
    ("bfco", "power"): "BFCO_PowerAttack{n}.hkx",
    ("bfco", "sprint"): "BFCO_SprintAttack.hkx",
    ("bfco", "jump"): "BFCO_JumpAttack.hkx",
}


def file_name(fw, kind, n=1):
    return NAMES[(fw, kind)].format(n=n)


def hand_speed(rt, names, parents, t, q, fps, hand="R"):
    """(T,) how fast the weapon hand moves, cm/s (world), lightly smoothed."""
    wp = rt.fk_world(names, parents, t, q)[0]
    p = wp[:, names.index(HAND[hand])] * rt.CM_PER_UNIT
    v = np.zeros(len(p))
    v[1:] = np.linalg.norm(np.diff(p, axis=0), axis=1) * fps
    v[0] = v[1] if len(v) > 1 else 0.0
    k = np.ones(3) / 3.0
    return np.convolve(v, k, mode="same")


def find_hits(speed, fps, min_gap=0.4, rel=0.55):
    """Frames where the hand is fastest (one per swing): local maxima above rel * the clip's top speed, at least
    min_gap s apart (the faster one wins)."""
    top = float(speed.max()) if len(speed) else 0.0
    cand = [i for i in range(1, len(speed) - 1)
            if speed[i] >= speed[i - 1] and speed[i] >= speed[i + 1] and speed[i] >= rel * top]
    cand.sort(key=lambda i: -speed[i])
    keep = []
    for i in cand:
        if all(abs(i - j) >= min_gap * fps for j in keep):
            keep.append(i)
    return sorted(keep)


def split_points(speed, hits):
    """The slowest frame between each pair of hits: where one swing ends and the next begins."""
    return [a + int(np.argmin(speed[a:b + 1])) for a, b in zip(hits, hits[1:])]


def events(fw, dur, hit, next_n, power=False, next_power_n=None):
    """[(time s, text)] for one attack file. hit: s (the HitFrame); next_n: the attack the next light press plays
    (next_power_n: the next power press; default the same number). Timings from the decoded files, relative to the
    hit (MCO: Geralt mco_attack1; BFCO: the framework's own 1hm BFCO_Attack1)."""
    clamp = lambda x: round(min(max(0.0, x), dur), 4)
    npw = next_power_n or next_n
    if fw == "mco":
        ev = [(0.06, f"PIE.@SGVI|MCO_nextattack|{next_n}"), (0.06, f"PIE.@SGVI|MCO_nextpowerattack|{npw}"),
              (hit - 0.30, "preHitFrame"), (min(0.2, hit - 0.1), "CastOKStart"),
              (hit - 0.27, "MeleeTrace_Right_Start"), (hit - 0.13, "weaponSwing"), (hit, "HitFrame"),
              (hit + 0.20, "MeleeTrace_Right_Stop"), (hit + 0.07, "MCO_WinOpen"), (hit + 0.07, "MCO_PowerWinOpen"),
              (hit + 0.28, "MCO_Recovery"), (dur - 0.13, "MCO_WinClose"), (dur - 0.13, "MCO_PowerWinClose"),
              (dur, "attackStop")]
    else:
        ev = [(0.0, f"BFCO_NextIsAttack{next_n}"), (0.0, f"BFCO_NextIsPowerAttack{npw}"),
              (hit - 0.05, "weaponSwing"), (hit, "HitFrame"), (hit + 0.10, "BFCO_NextWinStart"),
              (hit + 0.10, "BFCO_NextPowerWinStart"), (hit + 0.55, "BFCO_DIY_recovery")]
    return sorted((clamp(tm), txt) for tm, txt in ev)


def root_motion(names, t, fps, step=0.1, smooth=0.3, min_cm=8.0, cm_per_unit=1.4288):
    """Take the body's travel on the floor out of the animation and return it as animmotion keys
    [(time s, "animmotion x y z")] (units, from the start; the game moves the character by them, so it doesn't slide
    back at the end of a lunge). Only the smoothed trend moves out (sways stay in the animation). t (T, B, 3) is
    changed in place. Under min_cm of travel: none (in place), returns []."""
    c = names.index(COM)
    xy = t[:, c, :2] - t[0, c, :2]
    n = max(1, int(round(smooth * fps)))
    pad = np.pad(xy, ((n, n), (0, 0)), mode="edge")
    k = np.ones(2 * n + 1) / (2 * n + 1)
    trend = np.stack([np.convolve(pad[:, i], k, mode="valid") for i in range(2)], axis=1)
    trend -= trend[0]
    if float(np.linalg.norm(trend, axis=1).max()) * cm_per_unit < min_cm:
        return []
    t[:, c, :2] -= trend
    T = len(t)
    idx = sorted(set(list(range(0, T, max(1, int(round(step * fps))))) + [T - 1]))
    return [(round(i / fps, 4), f"animmotion {trend[i, 0]:.3f} {trend[i, 1]:.3f} 0") for i in idx]
