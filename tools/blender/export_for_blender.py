"""Make vid2hkx animations importable in Blender (jgernandt's blender-hkx add-on, which reads 32-bit "LE" .hkx only).

  python -I export_for_blender.py <out_dir> <anim1.hkx|.xml> [anim2 ...] [--skeleton <skeleton.hkx|.xml>]

For every animation (our 64-bit SE .hkx, or the XML retarget.py writes) this writes `<name>_LE.hkx` (32-bit, the
format the add-on imports). It also writes `skeleton_LE.hkx` (the XPMSSE "Latest" skeleton our animations target)
and a how-to text next to them. Each LE file is verified: converted back to XML, its animation data must equal
the original's (same tracks, frames, transforms and floats).
Needs only hkxc (tools/serde-hkx) and Python's standard library.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
HKXC = os.path.join(PROJECT, "tools", "serde-hkx", "2.0.0", "hkxc.exe")
DEFAULT_SKELETON = os.path.join(PROJECT, "reference", "skeleton", "xpmse", "latest-hdt", "male", "skeleton.xml")


def hkxc(src, dst, fmt):
    r = subprocess.run([HKXC, "convert", "-i", src, "-o", dst, "-v", fmt], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dst):
        raise SystemExit(f"hkxc failed on {src} -> {fmt}:\n{r.stdout}{r.stderr}")


def pointer_size(path):
    with open(path, "rb") as f:
        head = f.read(0x40)
    if head[:8] != bytes.fromhex("57E0E05710C0C010"):
        raise SystemExit(f"{path}: not a Havok packfile")
    return head[0x10]


def anim_signature(xml_path):
    """The animation content that must survive the conversion, as comparable text."""
    root = ET.parse(xml_path).getroot()
    out = []
    for obj in root.iter("hkobject"):
        cls = obj.get("class") or ""
        if cls.startswith("hka") and "Animation" in cls and cls != "hkaAnimationContainer":
            for p in obj.findall("hkparam"):
                if p.get("name") in ("duration", "numberOfTransformTracks", "numberOfFloatTracks", "transforms",
                                     "floats", "data", "numFrames", "blockOffsets"):
                    out.append(p.get("name") + "=" + re.sub(r"\s+", " ", (p.text or "").strip()))
        if cls == "hkaAnimationBinding":
            for p in obj.findall("hkparam"):
                if p.get("name") in ("transformTrackToBoneIndices", "floatTrackToFloatSlotIndices", "blendHint"):
                    out.append(p.get("name") + "=" + re.sub(r"\s+", " ", (p.text or "").strip()))
    return out


HOWTO = """vid2hkx -> Blender (fine-tuning)
=================================

Files here
  *_LE.hkx          the animations, in 32-bit (Oldrim/LE) Havok format: the format the Blender add-on can READ
  skeleton_LE.hkx   the XPMSSE "Latest" skeleton (126 bones) the animations were made for

Tool you need
  blender-hkx by jgernandt (Havok animation import/export for Blender):
  https://github.com/jgernandt/blender-hkx   (use the Blender version its release page names)
  It reads 32-bit .hkx only, but EXPORTS both 32-bit and 64-bit (Skyrim SE). Hence the _LE files.

Import
  1. In Blender: File > Import > Havok Animation (.hkx); pick the *_LE.hkx file.
  2. When it asks for a skeleton, use skeleton_LE.hkx from this folder.
  3. Import settings: scale 1 (the add-on's guides use Scale 1). Keep the default axes unless the rig comes in
     rotated.
  4. Our animations: 30 fps, 99 animated bones (XPMSSE bones 0-98), scale 1.0 on every bone, and 4 float tracks
     (weapon / shield / magic visibility = 1.0).

Edit, then export back to Skyrim SE
  File > Export > Havok Animation (.hkx), choose the 64-bit (SE) option, the same skeleton, 30 fps.
  Put the result where the original came from (e.g. the OAR folder) and run Pandora.

Known pitfalls (from the modding community)
  * Export errors are often caused by a skeleton.hkx taken straight from the SE/AE archives. Use the skeleton
    provided here (it matches what the animation was made for).
  * If the rig imports lying down or mirrored, try the axis settings (some guides use Forward -Z, Up Y).
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("anims", nargs="+")
    ap.add_argument("--skeleton", default=DEFAULT_SKELETON)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="vid2hkx_blender_")
    ok = True
    try:
        # skeleton
        sk_out = os.path.join(a.out_dir, "skeleton_LE.hkx")
        hkxc(a.skeleton, sk_out, "win32")
        print(f"skeleton_LE.hkx: {os.path.getsize(sk_out)} bytes, pointer size {pointer_size(sk_out)}")
        for src in a.anims:
            name = re.sub(r"\.(hkx|xml)$", "", os.path.basename(src), flags=re.I)
            # reference XML of the source
            ref_xml = src if src.lower().endswith(".xml") else os.path.join(tmp, name + ".ref.xml")
            if ref_xml != src:
                hkxc(src, ref_xml, "xml")
            le = os.path.join(a.out_dir, name + "_LE.hkx")
            hkxc(src, le, "win32")
            back = os.path.join(tmp, name + ".le.xml")
            hkxc(le, back, "xml")
            same = anim_signature(ref_xml) == anim_signature(back)
            ps = pointer_size(le)
            ok &= same and ps == 4
            print(f"{name}_LE.hkx: {os.path.getsize(le)} bytes, pointer size {ps} (LE=4), "
                  f"animation data identical to source: {same}")
        with open(os.path.join(a.out_dir, "HOW_TO_USE_IN_BLENDER.txt"), "w", encoding="utf-8") as f:
            f.write(HOWTO)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ALL OK" if ok else "SOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
