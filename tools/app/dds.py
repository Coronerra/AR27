"""OStim menu icons: read and write the .dds files OStim's menu shows (128x128, DXT5, like the AR27 icon and the
icons in OStim's own packs). numpy + Pillow only (both already in the FAB venv).

    to_icon_dds(src, dst)    any image Pillow opens (.png, .jpg, .bmp, .webp...) or a .dds -> 128x128 DXT5 .dds
    read_dds(path)           DXT1 / DXT5 / uncompressed 32-bit .dds -> RGBA numpy array (H, W, 4), for previews
"""
import struct

import numpy as np

ICON = 128
DDSD = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000            # caps, height, width, pixelformat, linearsize
DDPF_FOURCC, DDPF_RGB, DDPF_ALPHA = 0x4, 0x40, 0x1


# ---------- writing (DXT5) ----------

def _rgb565(c):
    c = np.clip(np.round(c), 0, 255).astype(np.int32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)


def _from565(v):
    v = np.asarray(v, np.int32)
    r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float64)


def _color_block(px):
    """16 RGB pixels (16, 3) -> 8 bytes of DXT colour (4-colour mode: c0 > c1), end points on the main axis."""
    mean = px.mean(0)
    d = px - mean
    if np.allclose(d, 0):
        axis = np.array([1.0, 1.0, 1.0])
    else:
        w, v = np.linalg.eigh(d.T @ d)
        axis = v[:, -1]
    t = d @ axis
    c0, c1 = mean + axis * t.max(), mean + axis * t.min()
    e0, e1 = int(_rgb565(c0)), int(_rgb565(c1))
    if e0 < e1:
        e0, e1 = e1, e0
    if e0 == e1:                                       # flat block: 4-colour mode needs c0 > c1
        if e0 > 0:
            e1 = e0 - 1
        else:
            e0 = 1
    p0, p1 = _from565(e0), _from565(e1)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3])
    idx = np.argmin(((px[:, None, :] - pal[None]) ** 2).sum(-1), 1)
    bits = 0
    for i, k in enumerate(idx):
        bits |= int(k) << (2 * i)
    return struct.pack("<HHI", e0, e1, bits)


def _alpha_block(a):
    """16 alpha values -> 8 bytes of DXT5 alpha (8-value mode: a0 > a1)."""
    a0, a1 = int(a.max()), int(a.min())
    if a0 == a1:
        return struct.pack("<BB", a0, a1) + b"\0" * 6
    pal = [a0, a1] + [((7 - k) * a0 + k * a1) / 7 for k in range(1, 7)]
    idx = np.argmin(np.abs(a[:, None] - np.array(pal)[None]), 1)
    bits = 0
    for i, k in enumerate(idx):
        bits |= int(k) << (3 * i)
    return struct.pack("<BB", a0, a1) + bits.to_bytes(6, "little")


def _header(w, h, fourcc=b"DXT5", size=None):
    pf = struct.pack("<II4sIIIII", 32, DDPF_FOURCC, fourcc, 0, 0, 0, 0, 0)
    return (b"DDS " + struct.pack("<IIIIIII", 124, DDSD, h, w, size or (w * h), 0, 1) + b"\0" * 44 + pf
            + struct.pack("<IIIII", 0x1000, 0, 0, 0, 0))


def encode_dxt5(rgba):
    """(H, W, 4) uint8, H and W multiples of 4 -> DXT5 .dds bytes (one mip level)."""
    h, w = rgba.shape[:2]
    px = rgba.astype(np.float64)
    out = bytearray(_header(w, h))
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = px[by:by + 4, bx:bx + 4].reshape(16, 4)
            out += _alpha_block(blk[:, 3]) + _color_block(blk[:, :3])
    return bytes(out)


def to_icon_dds(src, dst, size=ICON):
    """Make an OStim menu icon: any image (or .dds) -> size x size DXT5 .dds at dst. The image is fitted inside the
    square (aspect kept, transparent margins). Returns dst."""
    from PIL import Image
    if src.lower().endswith(".dds"):
        img = Image.fromarray(read_dds(src), "RGBA")
    else:
        img = Image.open(src).convert("RGBA")
    img.thumbnail((size, size), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, ((size - img.size[0]) // 2, (size - img.size[1]) // 2))
    with open(dst, "wb") as f:
        f.write(encode_dxt5(np.asarray(canvas, np.uint8)))
    return dst


# ---------- reading ----------

def _dec_color(b, dxt1):
    e0, e1, bits = struct.unpack("<HHI", b)
    p0, p1 = _from565(e0), _from565(e1)
    if e0 > e1 or not dxt1:
        pal = [p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3]
        alpha = [255] * 4
    else:
        pal = [p0, p1, (p0 + p1) / 2, np.zeros(3)]
        alpha = [255, 255, 255, 0]
    idx = [(bits >> (2 * i)) & 3 for i in range(16)]
    return np.array([pal[k] for k in idx]), np.array([alpha[k] for k in idx], np.float64)


def _dec_alpha(b):
    a0, a1 = b[0], b[1]
    bits = int.from_bytes(b[2:8], "little")
    if a0 > a1:
        pal = [a0, a1] + [((7 - k) * a0 + k * a1) / 7 for k in range(1, 7)]
    else:
        pal = [a0, a1] + [((5 - k) * a0 + k * a1) / 5 for k in range(1, 5)] + [0, 255]
    return np.array([pal[(bits >> (3 * i)) & 7] for i in range(16)], np.float64)


def read_dds(path):
    """.dds (DXT1, DXT5 or uncompressed 32-bit, first mip level) -> (H, W, 4) uint8 RGBA."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"DDS ":
        raise ValueError(f"{path} isn't a .dds file")
    h, w = struct.unpack_from("<II", data, 12)
    flags, fourcc, bits, rm, gm, bm, am = struct.unpack_from("<I4sIIIII", data, 80)
    pos = 128
    out = np.zeros((h, w, 4), np.float64)
    if flags & DDPF_FOURCC and fourcc in (b"DXT1", b"DXT5", b"DXT3"):
        dxt1 = fourcc == b"DXT1"
        bs = 8 if dxt1 else 16
        for by in range(0, h, 4):
            for bx in range(0, w, 4):
                blk = data[pos:pos + bs]
                pos += bs
                if dxt1:
                    rgb, a = _dec_color(blk, True)
                elif fourcc == b"DXT5":
                    a = _dec_alpha(blk[:8])
                    rgb, _ = _dec_color(blk[8:], False)
                else:                                    # DXT3: explicit 4-bit alpha
                    raw = int.from_bytes(blk[:8], "little")
                    a = np.array([((raw >> (4 * i)) & 15) * 17 for i in range(16)], np.float64)
                    rgb, _ = _dec_color(blk[8:], False)
                tile = np.concatenate([rgb, a[:, None]], 1).reshape(4, 4, 4)
                hh, ww = min(4, h - by), min(4, w - bx)
                out[by:by + hh, bx:bx + ww] = tile[:hh, :ww]
        return out.astype(np.uint8)
    if flags & DDPF_RGB and bits == 32:
        px = np.frombuffer(data, np.uint32, w * h, pos).reshape(h, w)

        def chan(mask):
            if not mask:
                return np.full((h, w), 255.0)
            shift = (mask & -mask).bit_length() - 1
            return ((px & mask) >> shift).astype(np.float64) * 255.0 / (mask >> shift)
        return np.stack([chan(rm), chan(gm), chan(bm), chan(am)], -1).astype(np.uint8)
    raise ValueError(f"{path}: unsupported .dds format ({fourcc!r}); save it as DXT5 or as a .png instead")
