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
    # a range from the clip's first frame, or to its last, holds there instead of fading (Russ, 2026-12-05: a
    # drift fix from 2/3 of the way to the end must still apply on the last frame)
    if start <= 0.5 / fps:
        a[:] = 1.0
    if end >= (T - 1 - 0.5) / fps:
        b[:] = 1.0
    w = np.minimum(a, b)
    return w * w * (3 - 2 * w)                                   # smoothstep: no sudden start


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


def apply_studio(rt, names, parents, t, q, rest_t, rest_q, job, actor, ua, fps, log=None):
    """The Studio for one actor (0 / 1): whole clip, then every range. t, q changed in place."""
    st = job.get("studio") or {}
    if not st.get("on") or actor > 1:
        return
    whole = (st.get("actors") or [{}, {}])
    if actor < len(whole) and whole[actor]:
        for line in rt.studio_apply(names, parents, t, q, rest_t, rest_q, whole[actor], ua):
            log and log(f"studio, actor {actor + 1}: {line}")
        for line in rt.plant_feet(names, parents, t, q, rest_t, rest_q, whole[actor].get("plant") or []):
            log and log(f"studio, actor {actor + 1}: {line}")
    for i, r in enumerate(ranges(job), start=1):
        offs = (r.get("actors") or [{}, {}])
        if actor < len(offs) and offs[actor]:
            w = range_weight(len(t), fps, r.get("start", 0), r.get("end", 0), r.get("fade", 0))
            for line in (rt.studio_apply(names, parents, t, q, rest_t, rest_q, offs[actor], ua, weight=w)
                         + rt.plant_feet(names, parents, t, q, rest_t, rest_q, offs[actor].get("plant") or [],
                                         weight=w)):
                log and log(f"studio, actor {actor + 1}, range {i} ({r.get('start', 0):.1f}-{r.get('end', 0):.1f} s): "
                            f"{line}")
