"""Skinning for the 3D preview: the user's body meshes follow the animated skeleton (linear blend skinning).

Each mesh vertex is bound to up to 4 bones with weights; NiSkinData gives each bone's skin-to-bone matrix S (mesh
space -> that bone's space at bind time). With the bone's animated world matrix A, the vertex lands at
    sum_k  w_k * A_k * S_k * v.
The animation drives the 99 XPMSSE bones. Body meshes also use extra bones (breast, belly, butt, thigh helpers,
physics bones). Those follow a driver bone: A_u = A_d * B_d^-1 * B_u, with B = the bind matrix (inverse of S, or the
skeleton's rest pose for a driver the mesh doesn't list)."""
import re

import numpy as np

import nif

TORSO = ["NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]", "NPC Neck [Neck]",
         "NPC Head [Head]"]
DRIVERS = [  # (word in the bone name, driver bone; {s} = the bone's side L / R)
    ("breast", "NPC Spine2 [Spn2]"), ("belly", "NPC Spine1 [Spn1]"),
    ("butt", "NPC Pelvis [Pelv]"), ("genital", "NPC Pelvis [Pelv]"), ("penis", "NPC Pelvis [Pelv]"),
    ("scrot", "NPC Pelvis [Pelv]"), ("vagina", "NPC Pelvis [Pelv]"), ("pussy", "NPC Pelvis [Pelv]"),
    ("clit", "NPC Pelvis [Pelv]"), ("anus", "NPC Pelvis [Pelv]"), ("labia", "NPC Pelvis [Pelv]"),
    ("skirt", "NPC Pelvis [Pelv]"),
    ("thigh", "NPC {s} Thigh [{s}Thg]"), ("calf", "NPC {s} Calf [{s}Clf]"), ("knee", "NPC {s} Calf [{s}Clf]"),
    ("upperarm", "NPC {s} UpperArm [{s}Uar]"), ("bicep", "NPC {s} UpperArm [{s}Uar]"),
    ("forearm", "NPC {s} Forearm [{s}Lar]"), ("elbow", "NPC {s} Forearm [{s}Lar]"),
    ("clavicle", "NPC {s} Clavicle [{s}Clv]"), ("shoulder", "NPC {s} Clavicle [{s}Clv]"),
    ("neck", "NPC Neck [Neck]"), ("head", "NPC Head [Head]"), ("face", "NPC Head [Head]"),
    ("eye", "NPC Head [Head]"), ("jaw", "NPC Head [Head]"), ("mouth", "NPC Head [Head]"), ("lip", "NPC Head [Head]"),
    ("tongue", "NPC Head [Head]"), ("brow", "NPC Head [Head]"), ("cheek", "NPC Head [Head]"),
]


def mat(rot, pos):
    """4x4 from a scipy Rotation and a position."""
    m = np.eye(4)
    m[:3, :3] = rot.as_matrix()
    m[:3, 3] = pos
    return m


def rest_world(names, parents, rest_t, rest_q):
    """{bone name: 4x4 rest-pose world matrix} from the skeleton's reference pose."""
    W = [None] * len(names)
    out = {}
    for i in range(len(names)):
        L = mat(rest_q[i], rest_t[i])
        W[i] = L if parents[i] < 0 else W[parents[i]] @ L
        out[names[i]] = W[i]
    return out


def _side(name):
    m = re.search(r"(?:^|[\s\[_])([LR])(?=[\s\]_]|\w*$)", name)
    return m.group(1) if m else None


class MeshPart:
    def __init__(self, shape, src):
        self.name, self.src, self.texture_path = shape.name, src, shape.texture
        self.vh = np.c_[shape.verts, np.ones(len(shape.verts))]
        self.tris = shape.tris.astype(np.uint32)
        self.uvs = shape.uvs if shape.uvs is not None else np.zeros((len(shape.verts), 2))
        self.w, self.bidx = shape.weights, shape.bidx
        self.bones = shape.bones
        self.S = shape.skin
        self.B = np.linalg.inv(self.S)                      # bind matrices
        self.tex_image = None                               # PIL image (loaded by the caller)
        self.gl_tex = None


class ActorMesh:
    """All body parts of one actor, posed by bone world matrices."""

    def __init__(self, parts, anim_names, rest):
        self.parts = parts
        self.anim = set(anim_names)
        # the skeleton's bones were renamed to the standard names (retarget.canonical_names: the werewolf tags its
        # left arm '[RHnd]'...); give the mesh's bone names the same treatment, by name stem
        stem = {n.split("[")[0].strip().lower(): n for n in anim_names}
        for p in parts:
            p.bones = [b if b in self.anim else stem.get(b.split("[")[0].strip().lower(), b) for b in p.bones]
        self.rest = rest                                    # {name: rest world 4x4}
        self.missing = sorted({b for p in parts for b in p.bones if b not in self.anim})
        self.driver = {b: self._driver(b, parts) for b in self.missing}

    def _driver(self, b, parts):
        low = b.lower()
        side = _side(b)
        for word, d in DRIVERS:
            if word in low:
                d = d.format(s=side or "L") if "{s}" in d else d
                if d in self.anim:
                    return d
        # a name that doesn't say which body part (e.g. GT Softbody's "Soft_L101" chest bones): the nearest *torso*
        # bone by bind position. Soft tissue follows the body, never an arm or leg (they'd drag it along).
        bind = next(p.B[p.bones.index(b)] for p in parts if b in p.bones)
        best, bd = "NPC Pelvis [Pelv]", 1e18
        for n, m in self.rest.items():
            if n in self.anim and n in TORSO:
                dd = float(np.sum((m[:3, 3] - bind[:3, 3]) ** 2))
                if dd < bd:
                    best, bd = n, dd
        return best

    def pose(self, A):
        """A: {bone name: animated world 4x4}. Returns [(part, verts (V,3), normals (V,3))]."""
        out = []
        for p in self.parts:
            M = np.empty((len(p.bones), 4, 4))
            for k, b in enumerate(p.bones):
                if b in A:
                    M[k] = A[b] @ p.S[k]
                else:
                    d = self.driver[b]
                    Bd = self.rest.get(d)                    # the skeleton's rest pose (character space)
                    if Bd is None:
                        Bd = next((q.B[q.bones.index(d)] for q in self.parts if d in q.bones), np.eye(4))
                    M[k] = A[d] @ np.linalg.inv(Bd) @ p.B[k] @ p.S[k]
            Mk = M[p.bidx]                                   # (V, 4, 4, 4)
            v = np.einsum("vkij,vj->vki", Mk[..., :3, :], p.vh)
            verts = (v * p.w[..., None]).sum(1)
            out.append((p, verts, vertex_normals(verts, p.tris)))
        return out


def vertex_normals(v, tris):
    t = tris.astype(np.int64)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    n = np.zeros_like(v)
    for c in range(3):
        for k in range(3):
            n[:, c] += np.bincount(t[:, k], weights=fn[:, c], minlength=len(v))
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def load_actor(res, sex, anim_names, rest, log=print, files=None):
    """An ActorMesh for that sex from the user's game (body, hands, feet, head), or from the given game paths (a
    beast's meshes). Shapes without a texture (physics and collision helpers in 3BA / HIMBO bodies) are left out."""
    parts = []
    if files is None:
        found = res.body_parts(sex)
    else:
        found = []
        for f in files:
            data, src = res.find(f)
            if data:
                found.append((f.split("\\")[-1], data, src))
    for fn, data, src in found:
        try:
            shapes, _ = nif.read(data)
        except Exception as e:  # noqa: BLE001
            log(f"{fn}: can't read ({e})")
            continue
        for s in shapes:
            if s.skin is None or s.weights is None or not s.texture:
                continue
            parts.append(MeshPart(s, f"{fn} ({src})"))
    if not parts:
        return None
    return ActorMesh(parts, anim_names, rest)
