"""Havok 2010 (Skyrim SE) animation helpers. Python standard library only.

Works on the XML that serde-hkx (`hkxc convert -v xml`) produces.

  decode_spline(xml_path)      -> Anim (local transforms per frame per track, float tracks)
  write_interleaved(anim, path) -> hkaInterleavedUncompressedAnimation XML (convert with hkxc -v amd64)

CLI:
  python -I hkanim.py check  <anim.xml> <skeleton.xml>
  python -I hkanim.py export <anim.xml> <out.xml> [--raise-r-upperarm DEG] --skeleton <skeleton.xml>
"""
import math
import struct
import sys
import xml.etree.ElementTree as ET


# ---------------- small quaternion / vector math (x, y, z, w) ----------------
def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def qnorm(q):
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


def qrot(q, v):
    x, y, z, _ = qmul(qmul(q, (v[0], v[1], v[2], 0.0)), qconj(q))
    return (x, y, z)


def qaxis(axis, deg):
    h = math.radians(deg) / 2
    s = math.sin(h)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h))


def qangle(a, b):
    d = abs(sum(x * y for x, y in zip(a, b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


# ---------------- XML helpers ----------------
def _param(obj, name):
    for p in obj.findall("hkparam"):
        if p.get("name") == name:
            return p
    raise KeyError(name)


def _ints(text):
    return [int(t) for t in text.split()]


def load_skeleton(path):
    root = ET.parse(path).getroot()
    sk = next(o for o in root.iter("hkobject") if o.get("class") == "hkaSkeleton")
    names = [b.find("hkparam[@name='name']").text for b in _param(sk, "bones").findall("hkobject")]
    parents = _ints(_param(sk, "parentIndices").text)
    return names, parents


# ---------------- spline decoding ----------------
ROT_SIZE = {0: 4, 1: 5, 2: 6, 3: 3, 4: 2, 5: 16}   # POLAR32, 40, 48, 24, STRAIGHT16, UNCOMPRESSED
ROT_ALIGN = {0: 4, 1: 1, 2: 2, 3: 1, 4: 2, 5: 4}


class Reader:
    def __init__(self, data, pos):
        self.d, self.p = data, pos

    def u8(self):
        v = self.d[self.p]
        self.p += 1
        return v

    def u16(self):
        v = struct.unpack_from("<H", self.d, self.p)[0]
        self.p += 2
        return v

    def f32(self):
        v = struct.unpack_from("<f", self.d, self.p)[0]
        self.p += 4
        return v

    def raw(self, n):
        v = self.d[self.p:self.p + n]
        self.p += n
        return v

    def align(self, a, base):
        r = (self.p - base) % a
        if r:
            self.p += a - r


def _quat40(b):
    v = int.from_bytes(b, "little")
    m = 0xFFF
    vals = [((v >> s) & m) - 2047 for s in (0, 12, 24)]
    f = 1.0 / (2047 * math.sqrt(2))
    c = [x * f for x in vals]
    shift = (v >> 36) & 3
    neg = (v >> 38) & 1
    w = math.sqrt(max(0.0, 1.0 - sum(x * x for x in c)))
    if neg:
        w = -w
    c.insert(shift, w)
    return tuple(c)


def _quat48(b):
    x, y, z = struct.unpack("<3H", b)
    shift = ((y >> 14) & 2) | ((x >> 15) & 1)
    neg = (z >> 15) & 1
    f = 1.0 / (32767 * math.sqrt(2))   # values are 15-bit, centred on 0x3FFF
    c = [((x & 0x7FFF) - 0x3FFF) * f, ((y & 0x7FFF) - 0x3FFF) * f, ((z & 0x7FFF) - 0x3FFF) * f]
    w = math.sqrt(max(0.0, 1.0 - sum(t * t for t in c)))
    if neg:
        w = -w
    c.insert(shift, w)
    return tuple(c)


def _read_quat(r, qt):
    b = r.raw(ROT_SIZE[qt])
    if qt == 1:
        return _quat40(b)
    if qt == 2:
        return _quat48(b)
    if qt == 5:
        return struct.unpack("<4f", b)
    raise NotImplementedError(f"rotation quantization {qt} not implemented (not used by the test clip)")


def _find_span(n, p, u, U):
    if u >= U[n + 1]:
        return n
    if u <= U[p]:
        return p
    lo, hi = p, n + 1
    mid = (lo + hi) // 2
    while u < U[mid] or u >= U[mid + 1]:
        if u < U[mid]:
            hi = mid
        else:
            lo = mid
        mid = (lo + hi) // 2
    return mid


def _basis(i, u, p, U):
    N = [1.0] + [0.0] * p
    left = [0.0] * (p + 1)
    right = [0.0] * (p + 1)
    for j in range(1, p + 1):
        left[j] = u - U[i + 1 - j]
        right[j] = U[i + j] - u
        saved = 0.0
        for r in range(j):
            den = right[r + 1] + left[j - r]
            tmp = N[r] / den if den else 0.0
            N[r] = saved + right[r + 1] * tmp
            saved = left[j - r] * tmp
        N[j] = saved
    return N


class Spline:
    def __init__(self, degree, knots, cps):
        self.p, self.U, self.P = degree, list(knots), cps

    def at(self, u):
        n = len(self.P) - 1
        if self.p == 0 or n == 0:
            return self.P[min(n, max(0, int(u)))]
        i = _find_span(n, self.p, u, self.U)
        N = _basis(i, u, self.p, self.U)
        dim = len(self.P[0])
        return tuple(sum(N[j] * self.P[i - self.p + j][k] for j in range(self.p + 1)) for k in range(dim))


def _read_vec_section(r, types, qbits, default, base):
    spline_ax = [(types >> (4 + i)) & 1 for i in range(3)]
    static_ax = [(types >> i) & 1 for i in range(3)]
    if any(spline_ax):
        num_items = r.u16()
        degree = r.u8()
        knots = r.raw(num_items + degree + 2)
        r.align(4, base)
        lo, hi, const = [0.0] * 3, [0.0] * 3, list(default)
        for i in range(3):
            if spline_ax[i]:
                lo[i], hi[i] = r.f32(), r.f32()
            elif static_ax[i]:
                const[i] = r.f32()
        qmax = 255.0 if qbits == 0 else 65535.0
        cps = []
        for _ in range(num_items + 1):
            v = list(const)
            for i in range(3):
                if spline_ax[i]:
                    q = r.u8() if qbits == 0 else r.u16()
                    v[i] = lo[i] + (hi[i] - lo[i]) * q / qmax
            cps.append(tuple(v))
        r.align(4, base)
        return Spline(degree, knots, cps)
    v = list(default)
    for i in range(3):
        if static_ax[i]:
            v[i] = r.f32()
    return tuple(v)


def _read_rot_section(r, types, qt, base):
    if types & 0xF0:
        num_items = r.u16()
        degree = r.u8()
        knots = r.raw(num_items + degree + 2)
        r.align(ROT_ALIGN[qt], base)
        cps = [_read_quat(r, qt) for _ in range(num_items + 1)]
        r.align(4, base)
        return Spline(degree, knots, cps)
    if types & 0x0F:
        r.align(ROT_ALIGN[qt], base)
        q = _read_quat(r, qt)
        r.align(4, base)
        return q
    return (0.0, 0.0, 0.0, 1.0)


class Anim:
    pass


def decode_spline(path):
    root = ET.parse(path).getroot()
    a = next(o for o in root.iter("hkobject") if o.get("class") == "hkaSplineCompressedAnimation")
    anim = Anim()
    anim.duration = float(_param(a, "duration").text)
    nt = int(_param(a, "numberOfTransformTracks").text)
    nf = int(_param(a, "numberOfFloatTracks").text)
    anim.num_frames = int(_param(a, "numFrames").text)
    nblocks = int(_param(a, "numBlocks").text)
    mfpb = int(_param(a, "maxFramesPerBlock").text)
    maskq = int(_param(a, "maskAndQuantizationSize").text)
    block_offs = _ints(_param(a, "blockOffsets").text)
    float_offs = _ints(_param(a, "floatBlockOffsets").text)
    data = bytes(_ints(_param(a, "data").text))
    binding = next(o for o in root.iter("hkobject") if o.get("class") == "hkaAnimationBinding")
    anim.float_slots = _ints(_param(binding, "floatTrackToFloatSlotIndices").text or "")
    anim.track_to_bone = _ints(_param(binding, "transformTrackToBoneIndices").text or "")
    anim.skeleton_name = _param(binding, "originalSkeletonName").text
    anim.num_tracks, anim.num_float_tracks = nt, nf

    anim.blocks = []        # per block: list of (pos, rot, scale) curves per track; float values
    anim.block_report = []
    for b in range(nblocks):
        base = block_offs[b]
        masks = [data[base + 4 * t: base + 4 * t + 4] for t in range(nt)]
        fmasks = data[base + 4 * nt: base + 4 * nt + nf]
        r = Reader(data, base + maskq)
        tracks = []
        for t in range(nt):
            quant, ptypes, rtypes, stypes = masks[t]
            pos = _read_vec_section(r, ptypes, quant & 3, (0.0, 0.0, 0.0), base)
            rot = _read_rot_section(r, rtypes, (quant >> 2) & 0xF, base)
            scl = _read_vec_section(r, stypes, (quant >> 6) & 3, (1.0, 1.0, 1.0), base)
            tracks.append((pos, rot, scl))
        end_tracks = r.p - base
        # float tracks: only the all-static case is needed for the test clip
        fr = Reader(data, base + float_offs[b])
        floats = []
        for m in fmasks:
            if m & 0xF0:
                raise NotImplementedError("animated float tracks not implemented")
            floats.append(fr.f32() if m & 0x0F else 0.0)
        anim.blocks.append((tracks, floats))
        anim.block_report.append((b, base, end_tracks, float_offs[b]))
    anim.frames_per_block = mfpb - 1
    anim.masks0 = [data[4 * t: 4 * t + 4] for t in range(nt)]
    return anim


def _ev(c, u):
    return c.at(u) if isinstance(c, Spline) else c


def sample(anim, frame, block=None):
    """Local (pos, quat, scale) per track at an integer frame."""
    if block is None:
        block = min(frame // anim.frames_per_block, len(anim.blocks) - 1)
    u = frame - block * anim.frames_per_block
    tracks, _ = anim.blocks[block]
    return [(_ev(p, u), qnorm(_ev(q, u)), _ev(s, u)) for p, q, s in tracks]


def float_values(anim, frame):
    block = min(frame // anim.frames_per_block, len(anim.blocks) - 1)
    return anim.blocks[block][1]


def world(pose, parents):
    """Model-space (pos, quat) per track. Assumes identity binding (track i = bone i)."""
    out = []
    for i, (p, q, _s) in enumerate(pose):
        par = parents[i]
        if par < 0:
            out.append((p, q))
        else:
            pp, pq = out[par]
            wp = qrot(pq, p)
            out.append(((pp[0] + wp[0], pp[1] + wp[1], pp[2] + wp[2]), qmul(pq, q)))
    return out


# ---------------- writing ----------------
def _fmt(v):
    return "%.6f" % v


def write_interleaved(anim, frames, floats, path):
    nt, nf = anim.num_tracks, anim.num_float_tracks
    lines = []
    w = lines.append
    w('<?xml version="1.0" encoding="ascii"?>')
    w('<hkpackfile classversion="8" contentsversion="hk_2010.2.0-r1" toplevelobject="#0001">')
    w('\t<hksection name="__data__">')
    w('\t\t<hkobject name="#0003" class="hkaInterleavedUncompressedAnimation" signature="0x930af031">')
    w('\t\t\t<hkparam name="type">HK_INTERLEAVED_ANIMATION</hkparam>')
    w('\t\t\t<hkparam name="duration">%s</hkparam>' % _fmt(anim.duration))
    w('\t\t\t<hkparam name="numberOfTransformTracks">%d</hkparam>' % nt)
    w('\t\t\t<hkparam name="numberOfFloatTracks">%d</hkparam>' % nf)
    w('\t\t\t<hkparam name="extractedMotion">null</hkparam>')
    w('\t\t\t<hkparam name="annotationTracks" numelements="%d">' % nt)
    notes = sorted(getattr(anim, "annotations", None) or [])     # [(time s, text)]: on track 0, as the game's own
    for ti in range(nt):
        w('\t\t\t\t<hkobject>')
        w('\t\t\t\t\t<hkparam name="trackName"></hkparam>')
        if ti == 0 and notes:
            w('\t\t\t\t\t<hkparam name="annotations" numelements="%d">' % len(notes))
            for t, text in notes:
                safe = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                w('\t\t\t\t\t\t<hkobject>')
                w('\t\t\t\t\t\t\t<hkparam name="time">%s</hkparam>' % _fmt(t))
                w('\t\t\t\t\t\t\t<hkparam name="text">%s</hkparam>' % safe)
                w('\t\t\t\t\t\t</hkobject>')
            w('\t\t\t\t\t</hkparam>')
        else:
            w('\t\t\t\t\t<hkparam name="annotations" numelements="0"></hkparam>')
        w('\t\t\t\t</hkobject>')
    w('\t\t\t</hkparam>')
    w('\t\t\t<hkparam name="transforms" numelements="%d">' % (nt * len(frames)))
    for pose in frames:
        for p, q, s in pose:
            w('\t\t\t\t(%s)(%s)(%s)' % (" ".join(map(_fmt, p)), " ".join(map(_fmt, q)), " ".join(map(_fmt, s))))
    w('\t\t\t</hkparam>')
    w('\t\t\t<hkparam name="floats" numelements="%d">' % (nf * len(frames)))
    if nf:
        for fv in floats:
            w('\t\t\t\t' + " ".join(map(_fmt, fv)))
    w('\t\t\t</hkparam>')
    w('\t\t</hkobject>')
    w('\t\t<hkobject name="#0004" class="hkaAnimationBinding" signature="0x66eac971">')
    w('\t\t\t<hkparam name="originalSkeletonName">%s</hkparam>' % anim.skeleton_name)
    w('\t\t\t<hkparam name="animation">#0003</hkparam>')
    w('\t\t\t<hkparam name="transformTrackToBoneIndices" numelements="0"></hkparam>')
    w('\t\t\t<hkparam name="floatTrackToFloatSlotIndices" numelements="%d">%s</hkparam>'
      % (len(anim.float_slots), " ".join(map(str, anim.float_slots))))
    w('\t\t\t<hkparam name="blendHint">NORMAL</hkparam>')
    w('\t\t</hkobject>')
    w('\t\t<hkobject name="#0002" class="hkaAnimationContainer" signature="0x8dc20333">')
    w('\t\t\t<hkparam name="skeletons" numelements="0"></hkparam>')
    w('\t\t\t<hkparam name="animations" numelements="1">#0003</hkparam>')
    w('\t\t\t<hkparam name="bindings" numelements="1">#0004</hkparam>')
    w('\t\t\t<hkparam name="attachments" numelements="0"></hkparam>')
    w('\t\t\t<hkparam name="skins" numelements="0"></hkparam>')
    w('\t\t</hkobject>')
    w('\t\t<hkobject name="#0001" class="hkRootLevelContainer" signature="0x2772c11e">')
    w('\t\t\t<hkparam name="namedVariants" numelements="1">')
    w('\t\t\t\t<hkobject>')
    w('\t\t\t\t\t<hkparam name="name">Merged Animation Container</hkparam>')
    w('\t\t\t\t\t<hkparam name="className">hkaAnimationContainer</hkparam>')
    w('\t\t\t\t\t<hkparam name="variant">#0002</hkparam>')
    w('\t\t\t\t</hkobject>')
    w('\t\t\t</hkparam>')
    w('\t\t</hkobject>')
    w('\t</hksection>')
    w('</hkpackfile>')
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


# ---------------- commands ----------------
def cmd_check(anim_xml, skel_xml):
    anim = decode_spline(anim_xml)
    names, parents = load_skeleton(skel_xml)
    print(f"duration {anim.duration}s, {anim.num_frames} frames, {anim.num_tracks} tracks, "
          f"{anim.num_float_tracks} float tracks, {len(anim.blocks)} blocks, {anim.frames_per_block} frames/block")
    for b, base, end, fo in anim.block_report:
        print(f"block {b}: starts {base}, track data ends at +{end}, float data at +{fo}  "
              f"(gap {fo - end} bytes)")
    # 1) block seam: last frame of block b == first frame of block b+1
    worst = (0.0, 0.0, None)
    for b in range(len(anim.blocks) - 1):
        f = (b + 1) * anim.frames_per_block
        A, B = sample(anim, f, block=b), sample(anim, f, block=b + 1)
        for t in range(anim.num_tracks):
            dp = math.dist(A[t][0], B[t][0])
            da = qangle(A[t][1], B[t][1])
            if dp + da > worst[0] + worst[1]:
                worst = (dp, da, names[t])
    print(f"block seam worst: {worst[0]:.4f} units / {worst[1]:.3f} deg ({worst[2]})")
    # 2) smoothness: biggest per-frame rotation step on any track
    big = (0.0, None, None)
    prev = sample(anim, 0)
    for f in range(1, anim.num_frames):
        cur = sample(anim, f)
        for t in range(anim.num_tracks):
            d = qangle(prev[t][1], cur[t][1])
            if d > big[0]:
                big = (d, names[t], f)
        prev = cur
    print(f"largest frame-to-frame rotation step: {big[0]:.3f} deg ({big[1]}, frame {big[2]})")
    # 3) scale actually written
    scales = set()
    for f in (0, anim.num_frames // 2, anim.num_frames - 1):
        for p, q, s in sample(anim, f):
            scales.add(tuple(round(c, 4) for c in s))
    print(f"distinct scales written: {sorted(scales)}")
    pose = sample(anim, 0)
    for nm in ("NPC L Hand [LHnd]", "NPC R Hand [RHnd]", "NPC R UpperArm [RUar]", "NPC Head [Head]"):
        i = names.index(nm)
        print(f"frame 0 {nm}: mask {list(anim.masks0[i])} pos {tuple(round(c, 3) for c in pose[i][0])} "
              f"scale {pose[i][2]}")
    W = world(pose, parents)
    for nm in ("NPC Pelvis [Pelv]", "NPC Head [Head]", "NPC R Hand [RHnd]", "NPC L Hand [LHnd]", "NPC R Foot [Rft ]"):
        i = names.index(nm)
        print(f"frame 0 world {nm}: {tuple(round(c, 1) for c in W[i][0])}")
    print(f"float tracks (slots {anim.float_slots}): {float_values(anim, 0)}")


def cmd_export(anim_xml, out_xml, skel_xml, raise_deg):
    anim = decode_spline(anim_xml)
    names, parents = load_skeleton(skel_xml)
    ua = names.index("NPC R UpperArm [RUar]")
    elbow = names.index("NPC R Forearm [RLar]")
    frames, floats = [], []
    before_after = None
    for f in range(anim.num_frames):
        pose = sample(anim, f)
        if raise_deg:
            W = world(pose, parents)
            parent_q = W[parents[ua]][1]
            # rotate the upper arm in model space about the character's forward axis (+Y)
            R = qaxis((0.0, 1.0, 0.0), -raise_deg)
            p, q, s = pose[ua]
            new_q = qnorm(qmul(qmul(qconj(parent_q), qmul(R, parent_q)), q))
            pose[ua] = (p, new_q, s)
            if f == 0:
                W2 = world(pose, parents)
                before_after = (W[ua][0], W[elbow][0], W2[elbow][0])
        frames.append(pose)
        floats.append(float_values(anim, f))
    write_interleaved(anim, frames, floats, out_xml)
    print(f"wrote {out_xml}: {len(frames)} frames x {anim.num_tracks} tracks, "
          f"{anim.num_float_tracks} float tracks")
    if before_after:
        sh, e0, e1 = before_after
        def elev(e):
            v = (e[0] - sh[0], e[1] - sh[1], e[2] - sh[2])
            return math.degrees(math.atan2(v[2], math.hypot(v[0], v[1])))
        def ang(a, b):
            va = [a[i] - sh[i] for i in range(3)]
            vb = [b[i] - sh[i] for i in range(3)]
            c = sum(x * y for x, y in zip(va, vb)) / (math.hypot(*va) * math.hypot(*vb))
            return math.degrees(math.acos(max(-1, min(1, c))))
        print(f"frame 0 right elbow (model space, Z up, +Y forward): {tuple(round(c, 1) for c in e0)} -> "
              f"{tuple(round(c, 1) for c in e1)}")
        print(f"upper-arm elevation {elev(e0):.1f} deg -> {elev(e1):.1f} deg; swing {ang(e0, e1):.1f} deg")


if __name__ == "__main__":
    a = sys.argv
    if len(a) >= 4 and a[1] == "check":
        cmd_check(a[2], a[3])
    elif len(a) >= 3 and a[1] == "export":
        skel = a[a.index("--skeleton") + 1]
        deg = float(a[a.index("--raise-r-upperarm") + 1]) if "--raise-r-upperarm" in a else 0.0
        cmd_export(a[2], a[3], skel, deg)
    else:
        print(__doc__)
        sys.exit(2)
