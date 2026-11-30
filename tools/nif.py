"""Minimal Skyrim SE .nif reader for the 3D preview: skinned meshes (BSTriShape / BSDynamicTriShape) with their
bones, skin bind transforms and diffuse texture path. Pure Python + numpy, read only.

Format: NIF 20.2.0.7, user version 12, BS version 100 (Skyrim SE). The header lists every block's type and size, so
blocks we don't need are skipped. Skinned SE meshes keep their vertices in NiSkinPartition (one shared buffer, vertex
bone indices refer to the skin instance's bone list); unskinned ones in the BSTriShape itself.
Reference: the NifTools nif.xml format description."""
import struct

import numpy as np

# vertex flags (vertex descriptor bits 44+)
VF_VERTEX, VF_UV, VF_UV2, VF_NORMAL, VF_TANGENT, VF_COLORS, VF_SKINNED, VF_LAND, VF_EYE, VF_FULLPREC = (
    0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x400)


class Reader:
    def __init__(self, data):
        self.d, self.o = data, 0

    def take(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.o)
        self.o += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def bytes(self, n):
        b = self.d[self.o:self.o + n]
        self.o += n
        return b

    def sstr(self):                     # byte length + chars (export info)
        n = self.take("B")
        return self.bytes(n).rstrip(b"\0").decode("cp1252", "replace")

    def lstr(self):                     # uint32 length + chars
        n = self.take("I")
        return self.bytes(n).decode("cp1252", "replace")


class Shape:
    """One mesh: verts (V,3), uvs (V,2), normals (V,3) or None, tris (T,3), bones [names], skin (bones, 4, 4)
    skin-to-bone matrices, weights (V,4), bidx (V,4), transform (4,4) of the shape, texture (diffuse path) or ''."""

    def __init__(self, name):
        self.name = name
        self.verts = self.uvs = self.normals = self.tris = self.weights = self.bidx = None
        self.bones, self.skin, self.texture, self.transform = [], None, "", np.eye(4)


def _decode_vertices(buf, n, desc):
    """Vertex buffer -> dict of arrays, using the descriptor's per-attribute offsets (4-byte units)."""
    size = (desc & 0xF) * 4
    flags = desc >> 44
    off = lambda k: ((desc >> (4 * k)) & 0xF) * 4          # noqa: E731
    raw = np.frombuffer(bytes(buf[:n * size]), np.uint8).reshape(n, size)
    out = {}
    if flags & VF_VERTEX:                         # Skyrim SE: always full-precision floats (half floats are FO4's)
        out["pos"] = raw[:, 0:12].copy().view("<f4").reshape(n, 3).astype(float)
    if flags & VF_UV:
        o = off(2)
        out["uv"] = raw[:, o:o + 4].copy().view("<f2").reshape(n, 2).astype(float)
    if flags & VF_NORMAL:
        o = off(4)
        out["normal"] = raw[:, o:o + 3].astype(float) / 127.5 - 1.0
    if flags & VF_SKINNED:
        o = off(7)
        out["weights"] = raw[:, o:o + 8].copy().view("<f2").reshape(n, 4).astype(float)
        out["bidx"] = raw[:, o + 8:o + 12].astype(int)
    return out


def _transform(rot9, trans, scale):
    m = np.eye(4)
    m[:3, :3] = np.array(rot9, float).reshape(3, 3) * scale
    m[:3, 3] = trans
    return m


def read(data):
    """Parse a Skyrim SE .nif (bytes). Returns (shapes [Shape], nodes {name: 4x4 local transform})."""
    r = Reader(data)
    line_end = data.index(b"\n")
    r.o = line_end + 1
    ver, _endian, user_ver, nblocks = r.take("I"), r.take("B"), r.take("I"), r.take("I")
    bsver = r.take("I")
    if ver != 0x14020007 or bsver != 100:
        raise ValueError(f"not a Skyrim SE nif (version {ver:#x}, BS {bsver})")
    for _ in range(3):
        r.sstr()
    ntypes = r.take("H")
    types = [r.lstr() for _ in range(ntypes)]
    tidx = [r.take("H") for _ in range(nblocks)]
    sizes = [r.take("I") for _ in range(nblocks)]
    nstr = r.take("I")
    r.take("I")
    strings = [r.lstr() for _ in range(nstr)]
    ngroups = r.take("I")
    r.o += 4 * ngroups
    starts = []
    for s in sizes:
        starts.append(r.o)
        r.o += s
    btype = [types[t] for t in tidx]

    def at(i):
        return Reader(data[starts[i]:starts[i] + sizes[i]])

    def sref(x):
        return strings[x] if 0 <= x < len(strings) else ""

    def objnet(b):                    # NiObjectNET: name, extra data, controller
        name = sref(b.take("i"))
        ne = b.take("I")
        b.o += 4 * ne + 4
        return name

    def avobject(b):                  # NiAVObject (BS 100): flags, transform, collision
        b.take("I")
        tr = b.take("3f")
        rot = b.take("9f")
        sc = b.take("f")
        b.take("i")
        return _transform(rot, tr, sc)

    nodes, names = {}, {}
    for i, t in enumerate(btype):
        if t in ("NiNode", "BSFadeNode", "BSLeafAnimNode", "BSTreeNode", "BSMultiBoundNode", "BSOrderedNode",
                 "BSValueNode", "NiBillboardNode", "BSMasterParticleSystem"):
            b = at(i)
            nm = objnet(b)
            nodes[nm] = avobject(b)
            names[i] = nm

    shapes = []
    for i, t in enumerate(btype):
        if t not in ("BSTriShape", "BSDynamicTriShape", "BSSubIndexTriShape"):
            continue
        b = at(i)
        sh = Shape(objnet(b))
        sh.transform = avobject(b)
        b.take("4f")                                   # bounding sphere
        skin_ref, shader_ref, _alpha = b.take("i"), b.take("i"), b.take("i")
        desc = b.take("Q")
        ntri, nvert, dsize = b.take("H"), b.take("H"), b.take("I")
        tris = None
        if dsize:
            vs = (desc & 0xF) * 4
            v = _decode_vertices(b.bytes(nvert * vs), nvert, desc)
            tris = np.frombuffer(b.bytes(ntri * 6), "<u2").reshape(ntri, 3).astype(int)
        else:
            v = {}
        dyn_pos = None
        if t == "BSDynamicTriShape":                    # head: full-precision positions follow
            b.take("I")                                 # particle data size (0)
            dyn = b.take("I") // 16                     # stored in bytes: 4 floats per vertex
            if dyn:
                dyn_pos = np.frombuffer(b.bytes(dyn * 16), "<f4").reshape(dyn, 4)[:, :3].astype(float)
                v["pos"] = dyn_pos
        # skin
        if skin_ref >= 0 and btype[skin_ref] in ("NiSkinInstance", "BSDismemberSkinInstance"):
            s = at(skin_ref)
            data_ref, part_ref, _root = s.take("i"), s.take("i"), s.take("i")
            nb = s.take("I")
            bone_refs = [s.take("i") for _ in range(nb)]
            sh.bones = [names.get(x, f"#{x}") for x in bone_refs]
            if data_ref >= 0:
                dd = at(data_ref)
                g = _transform(dd.take("9f"), dd.take("3f"), dd.take("f"))
                sh.skin_global = g
                nbd = dd.take("I")
                has_w = dd.take("B")
                mats = []
                for _ in range(nbd):
                    m = _transform(dd.take("9f"), dd.take("3f"), dd.take("f"))
                    dd.take("4f")
                    nv = dd.take("H")
                    if has_w:
                        dd.o += 6 * nv
                    mats.append(m)      # skin-to-bone: maps this mesh's own vertex space straight to the bone
                sh.skin = np.array(mats)
            if part_ref >= 0 and not dsize:
                p = at(part_ref)
                nparts = p.take("I")
                psize, pvsize, pdesc = p.take("I"), p.take("I"), p.take("Q")
                n = psize // pvsize if pvsize else 0
                v = _decode_vertices(p.bytes(psize), n, pdesc)
                tri_list = []
                for _ in range(nparts):
                    nv, nt, nbn, nst, nwp = (p.take("H") for _ in range(5))
                    p.o += 2 * nbn
                    if p.take("B"):
                        p.o += 2 * nv
                    if p.take("B"):
                        p.o += 4 * nv * nwp
                    strip_lens = [p.take("H") for _ in range(nst)]
                    if p.take("B"):
                        if nst:
                            p.o += 2 * sum(strip_lens)
                        else:
                            p.o += 6 * nt
                    if p.take("B"):
                        p.o += nv * nwp
                    p.take("B")                         # LOD level
                    p.take("B")                         # global vertex buffer
                    p.take("Q")                         # vertex desc
                    tri_list.append(np.frombuffer(p.bytes(6 * nt), "<u2").reshape(nt, 3).astype(int))
                tris = np.concatenate(tri_list) if tri_list else np.zeros((0, 3), int)
        if dyn_pos is not None and "pos" not in v:      # skinned head: positions from the dynamic block
            v["pos"] = dyn_pos
        if "pos" not in v or tris is None:
            continue
        sh.verts, sh.tris = v["pos"], tris
        sh.uvs = v.get("uv")
        sh.normals = v.get("normal")
        sh.weights, sh.bidx = v.get("weights"), v.get("bidx")
        # diffuse texture: shader property -> texture set
        if shader_ref >= 0 and btype[shader_ref] == "BSLightingShaderProperty":
            sp = at(shader_ref)
            sp.take("I")                                # shader type
            objnet(sp)
            sp.take("2I")                               # shader flags 1, 2
            sp.take("4f")                               # uv offset, uv scale
            ts = sp.take("i")
            if ts >= 0 and btype[ts] == "BSShaderTextureSet":
                tb = at(ts)
                nt = tb.take("i")
                tex = [tb.lstr() for _ in range(max(0, nt))]
                sh.texture = tex[0] if tex else ""
        shapes.append(sh)
    return shapes, nodes
