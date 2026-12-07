"""Read an animation you already have, to edit it in AR27 (the Edit animation tab): a game-style .hkx
(spline-compressed), one AR27 made (interleaved uncompressed), 32- or 64-bit, or its .xml (hkxc's format), or a
.glb / .gltf back from Blender (gltfanim.py).

read() returns the animation on the chosen skeleton as local bone translations + rotations, the same form the
retargeter produces, so the Studio, the 3D preview and the export treat it exactly like an animation made from a
video. Bones the file doesn't animate keep the skeleton's rest pose. Its events (footsteps, hit frames) are kept."""
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation as R

TYPES = [("Animation", "*.hkx *.xml *.glb *.gltf"), ("All files", "*.*")]


def to_xml(path, hkxc, work):
    """The animation as hkxc XML in `work` (a .hkx is converted; an .xml is used as it is)."""
    if path.lower().endswith(".xml"):
        return path
    os.makedirs(work, exist_ok=True)
    hk = os.path.join(work, "source_anim.hkx")
    xml = os.path.join(work, "source_anim.xml")
    shutil.copyfile(path, hk)                       # a path with spaces or odd characters: work on a copy
    if os.path.exists(xml):
        os.remove(xml)
    p = subprocess.run([hkxc, "convert", "-i", hk, "-o", xml, "-v", "xml"], capture_output=True, text=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.exists(xml):
        raise ValueError(f"{os.path.basename(path)}: the Havok converter couldn't read it. Is it an animation "
                         f".hkx? ({(p.stderr or p.stdout or '').strip()[-200:]})")
    return xml


def track_count(path, hkxc, work):
    """How many bone tracks the animation has (to find the skeleton it was made for)."""
    import gltfanim
    if gltfanim.is_gltf(path):
        return gltfanim.joint_count(path)
    with open(to_xml(path, hkxc, work), encoding="utf-8", errors="replace") as f:
        m = re.search(r'<hkparam name="numberOfTransformTracks">(\d+)', f.read())
    return int(m.group(1)) if m else 0


def read_tracks(xml):
    """(frames [[(pos xyz, quat xyzw) per track]], duration s, track -> bone list (empty = same order),
    annotations [(time s, text)]) from an animation XML."""
    import hkanim
    root = ET.parse(xml).getroot()
    kinds = {o.get("class") for o in root.iter("hkobject")}
    binding = next((o for o in root.iter("hkobject") if o.get("class") == "hkaAnimationBinding"), None)
    t2b = []
    if binding is not None:
        el = next((p for p in binding.findall("hkparam") if p.get("name") == "transformTrackToBoneIndices"), None)
        t2b = [int(x) for x in (el.text or "").split()] if el is not None else []
    with open(xml, encoding="utf-8", errors="replace") as f:
        txt = f.read()
    notes = [(float(t), s) for t, s in re.findall(
        r'<hkparam name="time">([-0-9.eE+]+)</hkparam>\s*<hkparam name="text">([^<]*)</hkparam>', txt)]
    if "hkaSplineCompressedAnimation" in kinds:
        an = hkanim.decode_spline(xml)
        frames = [[(p_, q_) for p_, q_, _s in hkanim.sample(an, fr)] for fr in range(an.num_frames)]
        return frames, an.duration, t2b, notes
    a = next((o for o in root.iter("hkobject") if o.get("class") == "hkaInterleavedUncompressedAnimation"), None)
    if a is None:
        raise ValueError("This file has no animation AR27 can read (it isn't a spline-compressed or uncompressed "
                         "Havok animation; a skeleton or a behaviour file?).")
    par = {p.get("name"): p for p in a.findall("hkparam")}
    nt = int(par["numberOfTransformTracks"].text)
    nums = [[float(v) for v in g.split(")")[0].split()] for g in par["transforms"].text.split("(")[1:]]
    per = [(nums[i][:3], nums[i + 1][:4]) for i in range(0, len(nums) - 2, 3)]          # (pos)(quat)(scale)
    frames = [per[f * nt:(f + 1) * nt] for f in range(len(per) // nt)]
    return frames, float(par["duration"].text), t2b, notes


def read(path, skel_xml, hkxc, work, anim_name=None):
    """The animation on the skeleton skel_xml: dict(names, parents, t (T, B, 3), q [B Rotation stacks], fps,
    duration, annotations, tracks, note). note: a warning when the file doesn't fit this skeleton."""
    import retarget as rt
    if not path or not os.path.exists(path):
        raise ValueError("Pick the animation file to edit (a .hkx, or its .xml).")
    import gltfanim
    if gltfanim.is_gltf(path):                      # back from Blender (.glb / .gltf)
        return gltfanim.read(path, skel_xml, anim_name)
    frames, duration, t2b, notes = read_tracks(to_xml(path, hkxc, work))
    if not frames or not frames[0]:
        raise ValueError(f"{os.path.basename(path)} has no frames.")
    n = len(frames[0])
    names, parents, rest_t, rest_q = rt.load_skeleton_rest(skel_xml, full=n > rt.N_TRACKS)   # 116 tracks: All bones
    B, T = len(names), len(frames)
    t = np.repeat(np.asarray(rest_t, float)[None], T, 0)
    q = np.repeat(np.stack([rest_q[b].as_quat() for b in range(B)])[None], T, 0)
    bone_of = t2b or list(range(n))
    used = 0
    for fr, pose in enumerate(frames):
        for ti, (p_, q_) in enumerate(pose):
            b = bone_of[ti] if ti < len(bone_of) else ti
            if 0 <= b < B:
                t[fr, b] = p_[:3]
                q[fr, b] = q_
                used += fr == 0
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    fps = (T - 1) / duration if duration > 0 and T > 1 else 30.0
    note = ""
    if n > B:
        note = (f"it has {n} bone tracks but this skeleton has {B} bones: it was probably made for another skeleton "
                f"(pick the right one under Skeleton)")
    elif used < min(n, B) * 0.9:
        note = f"only {used} of its {n} tracks fit this skeleton: was it made for another one?"
    return dict(names=list(names), parents=[int(x) for x in parents], t=t,
                q=[R.from_quat(q[:, b]) for b in range(B)], fps=float(fps), duration=float(duration),
                annotations=sorted(notes), tracks=n, note=note, frames=T)


def preview_data(a, sexes, skel_xml, profile):
    """The 3D preview's data (preview3d.load_preview's form) for an animation from read(): one actor per body."""
    return dict(names=a["names"], parents=a["parents"], fps=a["fps"],
                actors=[(a["t"].copy(), list(a["q"])) for _ in sexes], sexes=list(sexes), ua=[0.5] * len(sexes),
                kind="bodies", skeleton=skel_xml, profile=profile)


# New from scratch (request, 2026-12-05: "start a new animation without a video input ... the default standing
# position, the natural game's t-pose, or select a file"): one pose held for a few seconds, written as an animation
# XML that the Edit animation tab opens like any file. Then pose keys in the 3D view make it move.
NEW_KINDS = ("stand", "tpose", "file")
# a relaxed stand from the skeleton's bind pose (XPMSSE's bind pose has the arms ~45 deg down): upper arms in to the
# body, elbows a little bent forward, hands beside the thighs (Studio degrees, see retarget.studio_apply)
STAND = {"NPC L UpperArm [LUar]": [0.0, -18.0, 0.0], "NPC R UpperArm [RUar]": [0.0, 18.0, 0.0],
         "NPC L Forearm [LLar]": [15.0, 8.0, 0.0], "NPC R Forearm [RLar]": [15.0, -8.0, 0.0]}


def new_anim(kind, skel_xml, seconds, out_xml, src=None, frame="first", hkxc=None, work=None, fps=30.0):
    """Write a new animation: one pose held `seconds`. kind "stand" (relaxed standing), "tpose" (the skeleton's own
    bind pose) or "file" (the first or last frame of the animation `src`). Returns out_xml."""
    import retarget as rt
    names, parents, rest_t, rest_q = rt.load_skeleton_rest(skel_xml)
    B = len(names)
    if kind == "file":
        a = read(src, skel_xml, hkxc, work)
        f = 0 if frame == "first" else a["frames"] - 1
        t1 = np.asarray(a["t"][f], float)
        q1 = np.stack([a["q"][b][f].as_quat() for b in range(B)])
    else:
        t1 = np.asarray(rest_t, float)
        q1 = np.stack([rest_q[b].as_quat() for b in range(B)])
    T = max(2, int(round(float(seconds) * fps)) + 1)
    t = np.repeat(t1[None], T, 0)
    q = [R.from_quat(np.repeat(q1[b][None], T, 0)) for b in range(B)]
    if kind == "stand":
        rt.studio_apply(names, parents, t, q, rest_t, rest_q, STAND, 0.5)
    os.makedirs(os.path.dirname(os.path.abspath(out_xml)), exist_ok=True)
    rt.write_anim(out_xml, t, q, fps)
    return out_xml


# Chaining (request, 2026-12-05: "chain animations ... line up the second clip with those coordinates exact"): the first
# or last pose of another animation, which the next / previous clip is aligned to (adjust.apply_chain).
_POSES = {}


def pose_of(path, skel_xml, hkxc, work, last=True):
    """The last (or first) pose of an animation file: dict(name, names, t (B, 3), q (B, 4) xyzw), read once per
    file version."""
    path = os.path.abspath(path)
    key = (path, os.path.getmtime(path), skel_xml, bool(last))
    if key not in _POSES:
        a = read(path, skel_xml, hkxc, work)
        f = a["frames"] - 1 if last else 0
        _POSES[key] = dict(name=os.path.basename(path), names=list(a["names"]),
                           t=np.asarray(a["t"][f], float).copy(),
                           q=np.stack([a["q"][b][f].as_quat() for b in range(len(a["names"]))]))
        if len(_POSES) > 16:
            _POSES.pop(next(iter(_POSES)))
    return _POSES[key]
