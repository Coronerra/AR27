"""Windows port of FAB's scripts/download_g1.sh (FAB @ ddaa032): same pinned upstreams, same SHA256 checks,
same build step. Needed because the bash script breaks on Windows (CRLF checkout, `python3`, quoting).
Since 2026-12-01 the files come as plain HTTPS downloads of the pinned commits (raw.githubusercontent.com), so the
installer no longer needs Git; the SHA256 checks are unchanged.

  D:\\vid2hkx\\.venv\\Scripts\\python.exe fetch_g1.py --fab D:\\vid2hkx\\FAB --out D:\\vid2hkx\\cache\\fab\\g1
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

UNITREE_REPO = "https://github.com/unitreerobotics/unitree_ros.git"
UNITREE_COMMIT = "157ff950351e5f535e03c5d85a16b7d594b3dbcc"
G1D = "robots/g1_description"
MJLAB_REPO = "https://github.com/mujocolab/mjlab.git"
MJLAB_COMMIT = "5e3b2e6cf1f00b37515a6658d1972e47e6059da0"
MJLAB_G1 = "src/mjlab/asset_zoo/robots/unitree_g1/xmls"
SHA_URDF_SRC = "e1dc89366bf96aa33ba4ef211884f6d81320ddd2ac6f8b1ad82986e64008be31"
SHA_MJCF_SRC = "dfcfd8b41d0980695d0e75d76fdfd9965f71431a1c67afc31c8dbe730eb66c72"
SHA_REV1_SRC = "165fa7a5275745e45fa25e1bc78010c1055d81bb81c013b3c7bc8b9347a3b9c3"
SHA_MESHES = "3f6cb97fb490200971b713105953e3801fa095c8c63d648290fc047f813eca26"
SHA_CAPSULE = "d6026290f4264198a0e8064f94bca7f20f7d3c72e9f6b48c019531360a9a8395"
SHA_CAPSULE_MESHES = "10a553c1feae501b27b2e1278a8b7894bfd917cad5ddc236ff2f2c48e057a361"
BUILT = {"g1_29dof.urdf": "cd80ca7e64a594aaa8009be125e2a67551149fd87ae6f5e235ed42f7b946c495",
         "g1_29dof.xml": "037f9e611f3540bf407c732e352dfafe2119672380f4778a8763ab8de29b957d",
         "scene_g1_gate.xml": "04bd71dae3f8a824b4aa2de3f51bdfcd434ff494c1ba2bde3fe6385d7a2edb23",
         "g1_gate_robot.xml": "9cea3f18c00b0748c35a59e9271c8d95ef296ca6a0528a1522696ea8e30ea204"}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def need(ok, msg):
    if not ok:
        sys.exit("FAILED: " + msg)


def raw_url(repo, commit, path):
    """https://github.com/<owner>/<name>.git + commit + path -> the file's bytes as committed (no line-ending change)."""
    owner_name = repo.split("github.com/")[1].removesuffix(".git")
    return f"https://raw.githubusercontent.com/{owner_name}/{commit}/{urllib.parse.quote(path)}"


def fetch_files(d, repo, commit, paths):
    """Download these repo paths at the pinned commit into folder d (same relative layout)."""
    for p in paths:
        dst = os.path.join(d, *p.split("/"))
        if os.path.isfile(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        req = urllib.request.Request(raw_url(repo, commit, p), headers={"User-Agent": "AR27-installer"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dst + ".part", "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        os.replace(dst + ".part", dst)


def fetch(tmp, repo, commit, paths):
    d = tempfile.mkdtemp(prefix=os.path.basename(repo)[:-4] + ".", dir=tmp)
    fetch_files(d, repo, commit, paths)
    return d


def mesh_names(xml_path):
    with open(xml_path, encoding="utf-8") as f:
        return sorted(set(re.findall(r'file="([^"]+)"', f.read())))


def list_sha(folder, names):
    # what `sha256sum $NAMES | sha256sum` computes: the sha256 of the "<hash>  <name>\n" lines in that order
    lines = "".join(f"{sha(os.path.join(folder, n))}  {n}\n" for n in names)
    return hashlib.sha256(lines.encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fab", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="fab_g1_")
    try:
        # 1. Unitree g1_description
        src = [f"{G1D}/g1_29dof.urdf", f"{G1D}/g1_29dof.xml", f"{G1D}/g1_29dof_rev_1_0.xml"]
        d = fetch(tmp, UNITREE_REPO, UNITREE_COMMIT, src)
        s = os.path.join(d, *G1D.split("/"))
        for name, want in (("g1_29dof.urdf", SHA_URDF_SRC), ("g1_29dof.xml", SHA_MJCF_SRC),
                           ("g1_29dof_rev_1_0.xml", SHA_REV1_SRC)):
            need(sha(os.path.join(s, name)) == want, f"upstream {name} checksum")
        print("upstream g1_description: 3/3 SHA256 OK")
        meshes = mesh_names(os.path.join(s, "g1_29dof.xml"))
        fetch_files(d, UNITREE_REPO, UNITREE_COMMIT, [f"{G1D}/meshes/{m}" for m in meshes])
        need(list_sha(os.path.join(s, "meshes"), meshes) == SHA_MESHES, "upstream G1 meshes checksum")
        print(f"upstream G1 meshes: {len(meshes)} files, list SHA256 OK")
        # 2. FAB's files from it
        r = subprocess.run([sys.executable, os.path.join(a.fab, "scripts", "build_g1.py"), "--src", s, "--out", a.out],
                           capture_output=True, text=True)
        need(r.returncode == 0, "build_g1.py\n" + r.stdout + r.stderr)
        print("build_g1.py: OK")
        # 3. mjlab capsule model
        d = fetch(tmp, MJLAB_REPO, MJLAB_COMMIT, [f"{MJLAB_G1}/g1.xml"])
        m = os.path.join(d, *MJLAB_G1.split("/"))
        need(sha(os.path.join(m, "g1.xml")) == SHA_CAPSULE, "upstream mjlab g1.xml checksum")
        cm = mesh_names(os.path.join(m, "g1.xml"))
        fetch_files(d, MJLAB_REPO, MJLAB_COMMIT, [f"{MJLAB_G1}/assets/{f}" for f in cm])
        need(list_sha(os.path.join(m, "assets"), cm) == SHA_CAPSULE_MESHES, "upstream mjlab meshes checksum")
        print(f"upstream mjlab: g1.xml + {len(cm)} meshes SHA256 OK")
        os.makedirs(os.path.join(a.out, "assets"), exist_ok=True)
        shutil.copy2(os.path.join(m, "g1.xml"), os.path.join(a.out, "g1_mjlab.xml"))
        for f in cm:
            dst = os.path.join(a.out, "assets", f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(m, "assets", f), dst)
        # 4. checksums of the installed files
        need(sha(os.path.join(a.out, "g1_mjlab.xml")) == SHA_CAPSULE, "installed g1_mjlab.xml")
        diff = [n for n, w in BUILT.items() if sha(os.path.join(a.out, n)) != w]
        if diff:
            print("WARNING: built files differ in bytes from FAB's reference build (inputs verified):", ", ".join(diff))
        else:
            print("built files: 4/4 match FAB's reference SHA256")
        print("G1 description installed in", a.out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
