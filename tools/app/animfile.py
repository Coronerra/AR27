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


# Several files, several characters (request, 2026-12-07: "We need to be able to input multiple glb files ... If it is
# the same, it chains the animations. If it is different, it loads another body"): the Edit animation tab's
# characters (job key edit_actors). One character = dict(body, skeleton (custom only), meshes (custom only),
# files [dict(path, anim)]): its files play one after the other as one animation (join()).
BODIES = ("male", "female", "werewolf", "vampirelord", "custom")
BODY_LABELS = {"male": "Male", "female": "Female", "werewolf": "Werewolf / werebear", "vampirelord": "Vampire lord",
               "custom": "Other (own skeleton)"}


def actor_profile(actor):
    """The skeleton profile (skeletons.PROFILES) of a character: human for male / female."""
    b = actor.get("body") or "male"
    return "human" if b in ("male", "female") else b


def actor_job(actor):
    """A job fragment with the character's skeleton (for skeletons.skeleton_xml / anim_dir)."""
    return {"skeleton": {"profile": actor_profile(actor), "path": actor.get("skeleton") or ""}}


def actor_sex(actor):
    """male / female, or beast (one file, the beast's own body)."""
    b = actor.get("body") or "male"
    return b if b in ("male", "female") else "beast"


def actor_label(i, actor):
    files = actor.get("files") or []
    return (f"Character {i + 1} ({BODY_LABELS.get(actor.get('body'), actor.get('body'))}): "
            + " + ".join(os.path.basename(f["path"]) for f in files))


def _resample(a, fps):
    """The animation at another frame rate (linear positions, slerp turns); unchanged when it already is."""
    if abs(a["fps"] - fps) < 0.01:
        return a
    from scipy.spatial.transform import Slerp
    T = a["t"].shape[0]
    src = np.arange(T) / a["fps"]
    n = max(2, int(round(src[-1] * fps)) + 1)
    dst = np.minimum(np.arange(n) / fps, src[-1])
    t = np.stack([np.stack([np.interp(dst, src, a["t"][:, b, k]) for k in range(3)], -1)
                  for b in range(a["t"].shape[1])], 1)
    q = [Slerp(src, r)(dst) for r in a["q"]]
    return dict(a, t=t, q=q, fps=float(fps), frames=n, duration=float(dst[-1]))


def _widen(a, names, parents, rest_t, rest_q):
    """The animation on a longer bone list (a 99-track file joined to a 116-track one): missing bones at rest."""
    if list(a["names"]) == list(names):
        return a
    T, B = a["t"].shape[0], len(names)
    t = np.repeat(np.asarray(rest_t, float)[None], T, 0)
    q = np.repeat(np.stack([rest_q[b].as_quat() for b in range(B)])[None], T, 0)
    at = {n: i for i, n in enumerate(a["names"])}
    for b, n in enumerate(names):
        if n in at:
            t[:, b] = a["t"][:, at[n]]
            q[:, b] = a["q"][at[n]].as_quat()
    return dict(a, names=list(names), parents=list(parents), t=t, q=[R.from_quat(q[:, b]) for b in range(B)])


def join(parts, skel_xml, blend=0.5):
    """One character's files played one after the other, as one animation (read()'s form). Each next file is moved
    and turned on the floor to start where the one before ends, and eases from that exact pose over `blend` s
    (adjust.apply_chain, as a chained clip), then continues; its events move along. note: what was done."""
    import adjust
    import retarget as rt
    if len(parts) == 1:
        return parts[0]
    fps = parts[0]["fps"]
    notes = []
    if any(abs(p["fps"] - fps) >= 0.01 for p in parts):
        notes.append(f"files at another frame rate resampled to {fps:.0f} fps")
    parts = [_resample(p, fps) for p in parts]
    widest = max(parts, key=lambda p: len(p["names"]))
    if any(len(p["names"]) != len(widest["names"]) for p in parts):
        _n, _p, rest_t, rest_q = rt.load_skeleton_rest(skel_xml, full=True)
        parts = [_widen(p, widest["names"], widest["parents"], rest_t, rest_q) for p in parts]
    names, parents = list(widest["names"]), list(widest["parents"])
    t, q, ann = parts[0]["t"].copy(), [r for r in parts[0]["q"]], list(parts[0]["annotations"])
    for p in parts[1:]:
        B = len(names)
        pose = dict(name="", names=names, t=np.asarray(t[-1], float).copy(),
                    q=np.stack([q[b][-1].as_quat() for b in range(B)]))
        acts = [(p["t"].copy(), list(p["q"]))]
        for line in adjust.apply_chain(rt, names, parents, acts, fps, {"chain_blend": blend}, [pose], None):
            if line.startswith("chain: the scene"):          # (the per-actor seam line names no file here)
                notes.append(line.replace("chain: the scene moved", "file " + str(len(notes) + 2) + " moved")
                             .replace(" to start where the clip before ends", " to start where the one before ends"))
        t2, q2 = acts[0]
        dur = (t.shape[0] - 1) / fps
        t = np.concatenate([t, t2[1:]], 0)                       # its first frame is the seam (= the last one)
        q = [R.from_quat(np.concatenate([q[b].as_quat(), q2[b].as_quat()[1:]], 0)) for b in range(B)]
        ann += [(round(s + dur, 4), txt) for s, txt in p["annotations"]]
    T = t.shape[0]
    note = "; ".join([x["note"] for x in parts if x.get("note")] + notes)
    return dict(names=names, parents=[int(x) for x in parents], t=t, q=q, fps=float(fps),
                duration=(T - 1) / fps, annotations=sorted(ann), tracks=max(p["tracks"] for p in parts), note=note,
                frames=T, joined=len(parts))


def read_actor(actor, skel_xml, hkxc, work, blend=0.5):
    """A character of the Edit animation tab: its files read on its skeleton and joined (join())."""
    files = actor.get("files") or []
    if not files:
        raise ValueError("A character has no file.")
    parts = [read(f["path"], skel_xml, hkxc, work, anim_name=f.get("anim") or None) for f in files]
    return join(parts, skel_xml, blend)


def hold_to(a, T):
    """(t, q) of an animation lengthened to T frames by holding its last frame (characters of different lengths)."""
    n = a["t"].shape[0]
    if n >= T:
        return a["t"], list(a["q"])
    t = np.concatenate([a["t"], np.repeat(a["t"][-1:], T - n, 0)], 0)
    q = [R.from_quat(np.concatenate([r.as_quat(), np.repeat(r.as_quat()[-1:], T - n, 0)], 0)) for r in a["q"]]
    return t, q
