"""Animations as glTF (.glb), for Blender (request, 2026-12-07: "Importing via LE sucks. is there a better way to get
this out of AR27 and into blender?").

glTF is the open 3D format Blender imports and exports by itself (File > Import / Export > glTF 2.0): no add-on, no
32-bit LE copy, no separate skeleton file. write_glb() saves an animation as the skeleton (one joint per bone, its
rest pose) + one keyframe per frame for every bone; read() turns a .glb (ours, or one Blender exported after edits)
back into the form animfile.read() gives, so the Edit animation tab saves it as a game .hkx.

Conventions: glTF is in metres with Y up; Skyrim is in units (~70 per metre) with Z up. Only the top bone (NPC Root)
carries the axis change, so every other bone keeps the game's own local transforms (scaled to metres): Blender's
importer turns Y up back into Z up, so the character stands in Blender as in game. Events (footsteps, hits) and the
frame rate ride along in the file's "extras" (Blender keeps them only if Custom Properties is ticked on export; else
the Edit tab keeps none, see read())."""
import json
import os
import struct

import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp

UNITS_PER_M = 69.99
# Skyrim (x, y, z), Z up -> glTF (x, z, -y), Y up. Blender's importer maps glTF (x, y, z) -> (x, -z, y): back again.
C = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
RC = R.from_matrix(C)
TYPES = [("Blender / glTF", "*.glb *.gltf")]
EXTS = (".glb", ".gltf")


def is_gltf(path):
    return str(path).lower().endswith(EXTS)


# ---------------------------------------------------------------- write

def _mat(t, q):
    m = np.eye(4)
    m[:3, :3] = R.from_quat(q).as_matrix()
    m[:3, 3] = t
    return m


def _continuous(qs):
    """Quaternions (T, 4) with no sign flips frame to frame (so interpolation takes the short way)."""
    qs = np.array(qs, float)
    for i in range(1, len(qs)):
        if np.dot(qs[i], qs[i - 1]) < 0:
            qs[i] = -qs[i]
    return qs


def write_glb(path, names, parents, t, q, fps, rest_t, rest_q, annotations=None, name="animation"):
    """Save the animation (t (T, B, 3) units, q [B Rotation stacks (T,)], local, on the skeleton names / parents
    with rest pose rest_t (B, 3) / rest_q [B Rotation]) as a .glb at path."""
    B, T = len(names), int(t.shape[0])
    s = 1.0 / UNITS_PER_M
    rt_ = np.asarray(rest_t, float) * s
    rq = np.stack([rest_q[b].as_quat() for b in range(B)])
    at = np.asarray(t, float) * s
    aq = np.stack([q[b].as_quat() for b in range(B)], axis=1)           # (T, B, 4)
    for b in range(B):
        if parents[b] < 0:                                              # the axis change, on the top bone(s) only
            rt_[b] = C @ rt_[b]
            rq[b] = (RC * R.from_quat(rq[b])).as_quat()
            at[:, b] = at[:, b] @ C.T
            aq[:, b] = (RC * R.from_quat(aq[:, b])).as_quat()
    # inverse bind matrices from the rest pose (Blender builds the bones' rest from them)
    world = [None] * B
    order = sorted(range(B), key=lambda b: _depth(parents, b))
    for b in order:
        m = _mat(rt_[b], rq[b])
        world[b] = m if parents[b] < 0 else world[parents[b]] @ m
    ibm = np.stack([np.linalg.inv(w).T for w in world]).astype(np.float32)   # glTF: column-major

    blob = bytearray()
    views, accs = [], []

    def add(arr, typ, comp=5126, minmax=False):
        arr = np.ascontiguousarray(arr, dtype=np.float32)
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": arr.nbytes})
        blob.extend(arr.tobytes())
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": typ}
        if minmax:
            acc["min"] = [float(arr.min())]
            acc["max"] = [float(arr.max())]
        accs.append(acc)
        return len(accs) - 1

    times = add(np.arange(T, dtype=np.float32) / float(fps), "SCALAR", minmax=True)
    ibm_acc = add(ibm.reshape(B, 16), "MAT4")
    nodes = []
    for b in range(B):
        nd = {"name": names[b], "translation": [float(x) for x in rt_[b]], "rotation": [float(x) for x in rq[b]]}
        kids = [c for c in range(B) if parents[c] == b]
        if kids:
            nd["children"] = kids
        nodes.append(nd)
    roots = [b for b in range(B) if parents[b] < 0]
    samplers, channels = [], []
    for b in range(B):
        for path_, data, typ in (("translation", at[:, b], "VEC3"), ("rotation", _continuous(aq[:, b]), "VEC4")):
            samplers.append({"input": times, "output": add(data, typ), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": b, "path": path_}})
    # as JSON text: Blender keeps a text property exactly (a nested list would come back as Python's repr)
    extras = {"ar27": json.dumps({"name": name, "fps": float(fps), "units_per_metre": UNITS_PER_M,
                                  "events": [[float(tm), str(tx)] for tm, tx in (annotations or [])]})}
    doc = {"asset": {"version": "2.0", "generator": "AR27"},
           "scene": 0, "scenes": [{"name": name, "nodes": roots, "extras": extras}],
           "nodes": nodes, "skins": [{"name": "skeleton", "joints": list(range(B)), "skeleton": roots[0],
                                      "inverseBindMatrices": ibm_acc}],
           "animations": [{"name": name, "samplers": samplers, "channels": channels, "extras": extras}],
           "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accs}
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
    remember(name, fps, annotations)
    return path


def _depth(parents, b):
    d = 0
    while parents[b] >= 0:
        b, d = parents[b], d + 1
    return d


# ---------------------------------------------------------------- read

_COMP = {5126: (np.float32, 4, None), 5122: (np.int16, 2, 32767.0), 5123: (np.uint16, 2, 65535.0),
         5120: (np.int8, 1, 127.0), 5121: (np.uint8, 1, 255.0), 5125: (np.uint32, 4, None)}
_N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load(path):
    """(the glTF JSON, [buffers as bytes]) of a .glb or .gltf (with its .bin next to it or embedded)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"glTF":
        pos, doc, bins = 12, None, []
        while pos + 8 <= len(data):
            ln, kind = struct.unpack_from("<II", data, pos)
            chunk = data[pos + 8:pos + 8 + ln]
            if kind == 0x4E4F534A:
                doc = json.loads(chunk.decode("utf-8"))
            elif kind == 0x004E4942:
                bins.append(chunk)
            pos += 8 + ln
        if doc is None:
            raise ValueError("not a glTF file (no JSON part)")
        bufs = []
        for i, b in enumerate(doc.get("buffers", [])):
            bufs.append(bins[0] if "uri" not in b and bins else _uri(b["uri"], path))
        return doc, bufs
    doc = json.loads(data.decode("utf-8-sig"))
    return doc, [_uri(b["uri"], path) for b in doc.get("buffers", [])]


def _uri(uri, path):
    import base64
    import urllib.parse
    if uri.startswith("data:"):
        return base64.b64decode(uri.split(",", 1)[1])
    with open(os.path.join(os.path.dirname(os.path.abspath(path)), urllib.parse.unquote(uri)), "rb") as f:
        return f.read()


def accessor(doc, bufs, i):
    a = doc["accessors"][i]
    n, (dt, size, norm) = _N[a["type"]], _COMP[a["componentType"]]
    out = np.zeros((a["count"], n), np.float64)
    if "bufferView" in a:
        v = doc["bufferViews"][a["bufferView"]]
        buf = bufs[v.get("buffer", 0)]
        off = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride") or n * size
        raw = np.frombuffer(buf, dtype=np.uint8, count=stride * (a["count"] - 1) + n * size, offset=off)
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], n * size), (stride, 1))
        out = np.frombuffer(np.ascontiguousarray(rows).tobytes(), dtype=dt).reshape(a["count"], n).astype(np.float64)
        if norm and a.get("normalized"):
            out = np.maximum(out / norm, -1.0)
    return out


def _node_mat(nd):
    if "matrix" in nd:
        return np.array(nd["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    m[:3, :3] = R.from_quat(nd.get("rotation", [0, 0, 0, 1])).as_matrix() * np.array(nd.get("scale", [1, 1, 1]))
    m[:3, 3] = nd.get("translation", [0, 0, 0])
    return m


def _trs(nd):
    """(translation, quaternion xyzw) of a node (scale dropped: the game's bones don't scale)."""
    if "matrix" in nd:
        m = _node_mat(nd)
        sc = np.linalg.norm(m[:3, :3], axis=0)
        return m[:3, 3].copy(), R.from_matrix(m[:3, :3] / sc).as_quat()
    return np.array(nd.get("translation", [0, 0, 0]), float), np.array(nd.get("rotation", [0, 0, 0, 1]), float)


def joint_count(path):
    """How many of the file's nodes are skeleton joints (to find the skeleton it was made for)."""
    doc, _ = load(path)
    skins = doc.get("skins") or []
    return max((len(s.get("joints", [])) for s in skins), default=0)


CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache", "blender")


def remember(name, fps, annotations):
    """Keep the frame rate and events of an animation AR27 exported, by its name: if Blender's export drops them
    (Custom Properties unticked), read() takes them from here (same PC)."""
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(os.path.join(CACHE, _safe(name) + ".json"), "w", encoding="utf-8") as f:
            json.dump({"name": name, "fps": float(fps),
                       "events": [[float(tm), str(tx)] for tm, tx in (annotations or [])]}, f)
    except OSError:
        pass


def _recall(name):
    try:
        with open(os.path.join(CACHE, _safe(name) + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _safe(name):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(name))[:120] or "animation"


def animations(path):
    """The names of the animations in a .glb / .gltf (Blender exports every action: the original and edited
    copies), and the one read() picks by default."""
    doc, _ = load(path)
    return [a.get("name") or f"animation {i + 1}" for i, a in enumerate(doc.get("animations") or [])], _pick(doc)[1]


def _pick(doc, want=None):
    """(index, name) of the animation to use: the one named `want`; else the only one; else the one(s) not named like
    AR27's original (the user's edited copy), the last of them."""
    anims = doc.get("animations") or []
    names = [a.get("name") or f"animation {i + 1}" for i, a in enumerate(anims)]
    if not anims:
        return None, None
    if want in names:
        return names.index(want), want
    if len(anims) == 1:
        return 0, names[0]
    orig = None
    for src in (*anims, *(doc.get("scenes") or [])):
        e = _extras((src.get("extras") or {}).get("ar27"))
        if e.get("name"):
            orig = e["name"]
            break
    edited = [i for i, n in enumerate(names) if n != orig] if orig in names else []
    i = edited[-1] if edited else len(anims) - 1
    return i, names[i]


def read(path, skel_xml, anim_name=None):
    """The animation in a .glb / .gltf on the skeleton skel_xml: the dict animfile.read() returns (+ anim_name, the
    animation used, and animations, all of them). anim_name: which animation, when the file has several."""
    import retarget as rt
    doc, bufs = load(path)
    names, parents, rest_t, rest_q = rt.load_skeleton_rest(skel_xml, full=joint_count(path) > rt.N_TRACKS)
    B = len(names)
    gnodes = doc.get("nodes", [])
    by_name = {}
    for i, nd in enumerate(gnodes):
        by_name.setdefault(nd.get("name", ""), i)
    node_of = [by_name.get(n) for n in names]
    found = sum(x is not None for x in node_of)
    if found == 0:
        raise ValueError(f"{os.path.basename(path)} has none of this skeleton's bones (the armature's bones must "
                         "keep their game names, e.g. 'NPC Spine [Spn0]').")
    parent_of = {}
    for i, nd in enumerate(gnodes):
        for c in nd.get("children", []):
            parent_of[c] = i
    all_names = [a.get("name") or f"animation {i + 1}" for i, a in enumerate(doc.get("animations") or [])]
    ai, used = _pick(doc, anim_name)
    anim = doc["animations"][ai] if ai is not None else {}
    extras = {}
    for src in (anim, *(doc.get("scenes") or [])):
        e = _extras((src.get("extras") or {}).get("ar27"))
        if e:
            extras = e
            break
    recalled = False
    if not extras and used:
        extras = _recall(used)
        recalled = bool(extras)

    # every channel of the chosen animation, by (node, path)
    chans = {}
    t0, t1 = None, None
    for ch in anim.get("channels", []):
        nd, pth = ch["target"].get("node"), ch["target"].get("path")
        if nd is None or pth not in ("translation", "rotation", "scale"):
            continue
        smp = anim["samplers"][ch["sampler"]]
        tm = accessor(doc, bufs, smp["input"])[:, 0]
        val = accessor(doc, bufs, smp["output"])
        if smp.get("interpolation") == "CUBICSPLINE":
            val = val.reshape(len(tm), 3, -1)[:, 1]
        chans[(nd, pth)] = (tm, val, smp.get("interpolation", "LINEAR"))
        t0 = tm[0] if t0 is None else min(t0, tm[0])
        t1 = tm[-1] if t1 is None else max(t1, tm[-1])
    if t0 is None:
        t0, t1 = 0.0, 0.0
    bone_chans = {k: v for k, v in chans.items() if k[0] in set(x for x in node_of if x is not None)}
    rate = _key_rate(bone_chans)
    fps = float(extras.get("fps") or 0.0) or rate
    T = max(1, int(round((t1 - t0) * fps)) + 1)
    when = t0 + np.arange(T) / fps

    def trs_at(nd):
        """(T, 3) translation, (T, 4) rotation, (T, 3) scale of a node over the frames (its keys, else its pose)."""
        st, sq = _trs(gnodes[nd])
        sc = np.array(gnodes[nd].get("scale", [1, 1, 1]), float) if "matrix" not in gnodes[nd] else \
            np.linalg.norm(_node_mat(gnodes[nd])[:3, :3], axis=0)
        tr, qu, sl = np.repeat(st[None], T, 0), np.repeat(sq[None], T, 0), np.repeat(sc[None], T, 0)
        if (nd, "translation") in chans:
            tr = _sample_lin(*chans[(nd, "translation")][:2], when, chans[(nd, "translation")][2])
        if (nd, "rotation") in chans:
            qu = _sample_rot(*chans[(nd, "rotation")][:2], when, chans[(nd, "rotation")][2])
        if (nd, "scale") in chans:
            sl = _sample_lin(*chans[(nd, "scale")][:2], when, chans[(nd, "scale")][2])
        return tr, qu, sl

    def above(nd):
        """(T, 4, 4): what sits above the top bone (Blender's armature object, moved or not), per frame."""
        m = np.repeat(np.eye(4)[None], T, 0)
        p = parent_of.get(nd)
        while p is not None:
            tr, qu, sl = trs_at(p)
            mp = np.repeat(np.eye(4)[None], T, 0)
            mp[:, :3, :3] = R.from_quat(qu).as_matrix() * sl[:, None, :]
            mp[:, :3, 3] = tr
            m = mp @ m
            p = parent_of.get(p)
        return m

    s = UNITS_PER_M
    t = np.repeat(np.asarray(rest_t, float)[None], T, 0)
    q = np.repeat(np.stack([rest_q[b].as_quat() for b in range(B)])[None], T, 0)
    scaled, sc_all = False, None
    for b, nd in enumerate(node_of):
        if nd is None:
            continue
        tr, qu, sl = trs_at(nd)
        scaled |= bool(np.abs(sl - 1.0).max() > 1e-3)
        if parents[b] < 0 or node_of[parents[b]] is None:   # top bone: its world, then Skyrim's axes and units
            A = above(nd)
            sc = np.cbrt(np.abs(np.linalg.det(A[:, :3, :3])))
            sc[sc == 0] = 1.0
            if sc_all is None:
                sc_all = sc
            tr = np.einsum("tij,tj->ti", A[:, :3, :3], tr) + A[:, :3, 3]
            qu = (R.from_matrix(A[:, :3, :3] / sc[:, None, None]) * R.from_quat(qu)).as_quat()
            tr = tr @ C                                       # C is orthogonal: C.T @ x == x @ C
            qu = (RC.inv() * R.from_quat(qu)).as_quat()
        t[:, b] = tr * s
        q[:, b] = qu
    if sc_all is not None and np.abs(sc_all - 1.0).max() > 1e-6:   # a scaled armature object scales every bone
        for b, nd in enumerate(node_of):
            if nd is not None and not (parents[b] < 0 or node_of[parents[b]] is None):
                t[:, b] *= sc_all[:, None]
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    events = [(float(tm), str(tx)) for tm, tx in (extras.get("events") or [])]
    duration = (T - 1) / fps
    notes = []
    if len(all_names) > 1:
        notes.append(f"the file has {len(all_names)} animations ({', '.join(all_names)}): using '{used}'")
    if bone_chans and abs(rate - fps) > 0.5:
        notes.append(f"Blender's scene was at {rate:.0f} fps, the animation at {fps:.0f}: it was resampled (set "
                     f"Output > Frame Rate to {fps:.0f} in Blender before importing, for an exact round trip)")
    if found < B:
        miss = [n for n, x in zip(names, node_of) if x is None]
        notes.append(f"{len(miss)} of the skeleton's {B} bones aren't in the file (renamed or deleted? they keep "
                     f"their rest pose): {', '.join(miss[:4])}{' ...' if len(miss) > 4 else ''}")
    if scaled:
        notes.append("some bones are scaled in Blender: the game's bones don't scale, so that's dropped")
    if recalled:
        notes.append("events and frame rate taken from AR27's copy (the file had none: tick Include > Custom "
                     "Properties when exporting from Blender)")
    elif not extras:
        notes.append("no AR27 events in the file (tick Include > Custom Properties when exporting from Blender to "
                     "keep footsteps / hits)")
    return dict(names=list(names), parents=[int(x) for x in parents], t=t,
                q=[R.from_quat(q[:, b]) for b in range(B)], fps=fps, duration=float(duration),
                annotations=sorted(events), tracks=found, note="; ".join(notes), frames=T,
                anim_name=used, animations=all_names)


def _extras(e):
    """Our extras: a dict, or its JSON text (as we write it), or Python's repr of it (Blender's older way)."""
    if isinstance(e, dict):
        return e
    if isinstance(e, str):
        try:
            v = json.loads(e)
        except ValueError:
            import ast
            try:
                v = ast.literal_eval(e)
            except (ValueError, SyntaxError):
                return {}
        return v if isinstance(v, dict) else {}
    return {}


def _key_rate(chans):
    """The frame rate the keys were sampled at (Blender: the scene's), 30 if it can't be told."""
    steps = [np.median(np.diff(tm)) for tm, _v, _h in chans.values() if len(tm) > 2]
    if not steps:
        return 30.0
    return float(min(120, max(10, round(1.0 / float(np.median(steps))))))


def _sample_lin(tm, val, when, how):
    if len(tm) == 1:
        return np.repeat(val[:1], len(when), 0)
    if how == "STEP":
        i = np.clip(np.searchsorted(tm, when, side="right") - 1, 0, len(tm) - 1)
        return val[i]
    return np.stack([np.interp(when, tm, val[:, k]) for k in range(val.shape[1])], axis=1)


def _sample_rot(tm, val, when, how):
    val = val / np.linalg.norm(val, axis=1, keepdims=True)
    if len(tm) == 1:
        return np.repeat(val[:1], len(when), 0)
    if how == "STEP":
        return _sample_lin(tm, val, when, how)
    w = np.clip(when, tm[0], tm[-1])
    return Slerp(tm, R.from_quat(val))(w).as_quat()
