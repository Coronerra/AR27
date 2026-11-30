"""Minimal Skyrim SE BSA (v105) lister/extractor. Python standard library only.

Usage:
  python -I bsa_extract.py list    <archive.bsa> [substring]
  python -I bsa_extract.py extract <archive.bsa> <out_dir> <path-in-archive> [...]

Handles LZ4-frame-compressed files (SSE). Verifies the LZ4 content checksum
(xxHash32) when the frame has one, and the decompressed size always.
"""
import os
import struct
import sys


# ---------- xxHash32 (for LZ4 frame content checksums) ----------
P1, P2, P3, P4, P5 = 2654435761, 2246822519, 3266489917, 668265263, 374761393
M32 = 0xFFFFFFFF


def _rotl(x, r):
    return ((x << r) | (x >> (32 - r))) & M32


def xxh32(data, seed=0):
    n, i = len(data), 0
    if n >= 16:
        v1, v2, v3, v4 = (seed + P1 + P2) & M32, (seed + P2) & M32, seed & M32, (seed - P1) & M32
        while i + 16 <= n:
            a, b, c, d = struct.unpack_from("<4I", data, i)
            v1 = (_rotl((v1 + a * P2) & M32, 13) * P1) & M32
            v2 = (_rotl((v2 + b * P2) & M32, 13) * P1) & M32
            v3 = (_rotl((v3 + c * P2) & M32, 13) * P1) & M32
            v4 = (_rotl((v4 + d * P2) & M32, 13) * P1) & M32
            i += 16
        h = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & M32
    else:
        h = (seed + P5) & M32
    h = (h + n) & M32
    while i + 4 <= n:
        h = (_rotl((h + struct.unpack_from("<I", data, i)[0] * P3) & M32, 17) * P4) & M32
        i += 4
    while i < n:
        h = (_rotl((h + data[i] * P5) & M32, 11) * P1) & M32
        i += 1
    h ^= h >> 15
    h = (h * P2) & M32
    h ^= h >> 13
    h = (h * P3) & M32
    h ^= h >> 16
    return h


# ---------- LZ4 ----------
def _lz4_block(src, out):
    """Decode one LZ4 block, appending to bytearray `out` (which may hold earlier blocks)."""
    i, n = 0, len(src)
    while i < n:
        token = src[i]
        i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:  # last sequence has literals only
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off == 0 or off > len(out):
            raise ValueError("LZ4: bad match offset")
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        start = len(out) - off
        if off >= ml:
            out += out[start:start + ml]
        else:  # overlapping copy
            for k in range(ml):
                out.append(out[start + k])


def lz4_frame_decompress(buf):
    if struct.unpack_from("<I", buf, 0)[0] != 0x184D2204:
        raise ValueError("not an LZ4 frame")
    flg = buf[4]
    pos = 6  # magic(4) + FLG + BD
    content_size = None
    if flg & 0x08:
        content_size = struct.unpack_from("<Q", buf, pos)[0]
        pos += 8
    if flg & 0x01:
        pos += 4  # dictionary id
    pos += 1  # header checksum
    block_checksum, content_checksum = flg & 0x10, flg & 0x04
    out = bytearray()
    while True:
        size = struct.unpack_from("<I", buf, pos)[0]
        pos += 4
        if size == 0:
            break
        raw = size & 0x80000000
        size &= 0x7FFFFFFF
        block = buf[pos:pos + size]
        pos += size
        if block_checksum:
            if xxh32(block) != struct.unpack_from("<I", buf, pos)[0]:
                raise ValueError("LZ4: block checksum mismatch")
            pos += 4
        if raw:
            out += block
        else:
            _lz4_block(block, out)
    checked = False
    if content_checksum:
        if xxh32(bytes(out)) != struct.unpack_from("<I", buf, pos)[0]:
            raise ValueError("LZ4: content checksum mismatch")
        checked = True
    if content_size is not None and content_size != len(out):
        raise ValueError("LZ4: content size mismatch")
    return bytes(out), checked


# ---------- BSA v105 ----------
def read_index(f):
    hdr = f.read(36)
    magic, ver, _off, aflags, nfolders, nfiles, _tfol, _tfil, _fflags = struct.unpack("<4sIIIIIIIH", hdr[:34])
    if magic != b"BSA\0" or ver != 105:
        raise ValueError(f"unsupported archive: {magic!r} v{ver}")
    if not (aflags & 1 and aflags & 2):
        raise ValueError("archive lacks directory or file names")
    compressed_default = bool(aflags & 4)
    embed_names = bool(aflags & 0x100)
    counts = [struct.unpack("<QIIQ", f.read(24))[1] for _ in range(nfolders)]
    records = []
    for cnt in counts:
        nlen = f.read(1)[0]
        folder = f.read(nlen).rstrip(b"\0").decode("cp1252")
        for _ in range(cnt):
            _h, size, off = struct.unpack("<QII", f.read(16))
            records.append([folder, size, off])
    for r in records:
        name = bytearray()
        while (c := f.read(1)) != b"\0":
            name += c
        r[0] = r[0] + "\\" + name.decode("cp1252")
    assert len(records) == nfiles
    return records, compressed_default, embed_names


def read_file(f, rec, compressed_default, embed_names):
    path, size, off = rec
    compressed = compressed_default ^ bool(size & 0x40000000)
    size &= 0x3FFFFFFF
    f.seek(off)
    data = f.read(size)
    if embed_names:
        skip = data[0] + 1
        data = data[skip:]
    if not compressed:
        return data, "stored"
    orig = struct.unpack_from("<I", data, 0)[0]
    out, checked = lz4_frame_decompress(data[4:])
    if len(out) != orig:
        raise ValueError(f"{path}: size {len(out)} != expected {orig}")
    return out, "lz4, checksum OK" if checked else "lz4, size OK (no checksum in frame)"


def main(argv):
    if len(argv) < 3 or argv[1] not in ("list", "extract"):
        print(__doc__)
        return 2
    with open(argv[2], "rb") as f:
        recs, cdef, emb = read_index(f)
        if argv[1] == "list":
            sub = argv[3].lower() if len(argv) > 3 else ""
            for r in recs:
                if sub in r[0].lower():
                    print(r[0])
            return 0
        out_dir, wanted = argv[3], [w.lower().replace("/", "\\") for w in argv[4:]]
        by_path = {r[0].lower(): r for r in recs}
        for w in wanted:
            rec = by_path.get(w)
            if rec is None:
                print(f"NOT FOUND: {w}")
                continue
            data, how = read_file(f, rec, cdef, emb)
            dest = os.path.join(out_dir, *rec[0].split("\\"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as o:
                o.write(data)
            print(f"{rec[0]} -> {len(data)} bytes ({how})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
