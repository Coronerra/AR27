"""Windows / no-Git port of FAB's scripts/download_body_models.sh (FAB @ ddaa032): the body-model files FAB reads,
under <FAB_HOME>/body_models. Same sources and SHA256 checks; plain HTTPS downloads instead of git + bash.

  python fetch_body_models.py --home <FAB_HOME> --helpers           the public helper files (no sign-up needed):
                                                                    smpl/J_regressor_h36m.npy (SPIN's data release)
                                                                    and mhr/* (MHR's conversion assets, Apache-2.0);
                                                                    --manual-dir <folder>: use a data.tar.gz saved there
                                                                    by hand (its contents are SHA256-checked too)
  python fetch_body_models.py --home <FAB_HOME> --smpl <folder>     your SMPL download (SMPL for Python v1.1.0,
                                                                    unpacked): smpl/SMPL_NEUTRAL/MALE/FEMALE.pkl
"""
import argparse
import hashlib
import io
import os
import shutil
import sys
import tarfile
import tempfile

import ar27_net                      # downloads that trust the Windows certificate store (tools/ar27_net.py)

SPIN_URL = "http://visiondata.cis.upenn.edu/spin/data.tar.gz"
SHA_J36M = "c655cd7013d7829eb9acbebf0e43f952a3fa0305a53c35880e39192bfb6444a0"
MHR_RAW = "https://raw.githubusercontent.com/facebookresearch/MHR/85fc2cbaf77f606e41346cb791d8ad96a75e1a4b/" \
          "tools/mhr_smpl_conversion/assets/"
MHR_FILES = {
    "head_hand_mask.npz": "60a64a305731dcc1c09f167dfa844246443b3115ae05abebe3813aa64a9ba2ae",
    "mhr2smpl_mapping.npz": "4bfe2fd6abb598f38ba3a3aa5506ac45b4efb3cdaed7fe4757cfbbf20bbe6ac7",
    "mhr2smplx_mapping.npz": "d6d023f9f483be73cd4491d0ddf217450627263405c9bc6bf43795dfff809af1",
    "mhr_face_mask.ply": "db8ed4fca24a744b1e1f4ed9562f55aff837c9f270debbb34a9d1537a3ac62e1",
    "smpl2mhr_mapping.npz": "84f908ad534f470dc5db072a4aeb9ccb4f9aa4484d2bce2558cc1a346df95c98",
    "smplx2mhr_mapping.npz": "94742d378ccbd6058ce8aa0221d16726d1e5def45490685c223b2e87c6070f97",
    "subsampled_vertex_indices.npy": "76008acafd4468dda802e3ee5523b29fef4de8408cc5e1c65351d4145efc01aa",
}
SHA_NEUTRAL_PAPER = "98e65c74ad9b998783132f00880d1025a8d64b158e040e6ef13a557e5098bc42"
SPIN_FILE = "data.tar.gz"      # what the browser saves when you open SPIN_URL by hand


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dst):
    ar27_net.fetch_to(url, dst)


def manual_spin_file(manual_dir):
    """A hand-downloaded SPIN data.tar.gz (browsers may save it as 'data (1).tar.gz') in manual_dir, or None."""
    if not manual_dir or not os.path.isdir(manual_dir):
        return None
    names = sorted(n for n in os.listdir(manual_dir) if n.lower().startswith("data") and n.lower().endswith(".tar.gz"))
    return os.path.join(manual_dir, names[0]) if names else None


def helpers(out, manual_dir=None):
    os.makedirs(os.path.join(out, "smpl"), exist_ok=True)
    os.makedirs(os.path.join(out, "mhr"), exist_ok=True)
    j = os.path.join(out, "smpl", "J_regressor_h36m.npy")
    if not (os.path.isfile(j) and sha(j) == SHA_J36M):
        tmp = tempfile.mkdtemp(prefix="ar27_spin_")
        try:
            arc = manual_spin_file(manual_dir)
            if arc:
                print("using the file you downloaded yourself:", arc, flush=True)
            else:
                arc = os.path.join(tmp, "spin.tar.gz")
                print("downloading", SPIN_URL, flush=True)
                try:
                    download(SPIN_URL, arc)
                except ar27_net.DownloadError as e:
                    e.manual_dir, e.manual_name = manual_dir, SPIN_FILE
                    raise
            # the file's own SHA256 is checked below, so a hand-downloaded archive is held to the same standard
            try:
                with tarfile.open(arc) as t:
                    m = t.getmember("data/J_regressor_h36m.npy")
                    data = t.extractfile(m).read()
            except (tarfile.TarError, KeyError, EOFError, OSError) as e:
                sys.exit(f"FAILED: {arc} is not the SPIN data.tar.gz ({e}). Delete it and run install.bat again.")
            if hashlib.sha256(data).hexdigest() != SHA_J36M:
                sys.exit("FAILED: J_regressor_h36m.npy checksum mismatch")
            with open(j, "wb") as f:
                f.write(data)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("J_regressor_h36m.npy: SHA256 OK")
    for name, want in MHR_FILES.items():
        dst = os.path.join(out, "mhr", name)
        if os.path.isfile(dst) and sha(dst) == want:
            continue
        download(MHR_RAW + name, dst + ".part")
        if sha(dst + ".part") != want:
            os.remove(dst + ".part")
            sys.exit(f"FAILED: MHR {name} checksum mismatch")
        os.replace(dst + ".part", dst)
    print(f"MHR conversion assets: {len(MHR_FILES)}/{len(MHR_FILES)} SHA256 OK")


def smpl(src, out):
    """Copy the user's SMPL models under FAB's names (the neutral one is required)."""
    os.makedirs(os.path.join(out, "smpl"), exist_ok=True)
    files = {}
    for root, _d, names in os.walk(src):
        for n in names:
            files.setdefault(n.lower(), os.path.join(root, n))
    for g in ("neutral", "male", "female"):
        G = g.upper()
        f = (files.get(f"smpl_{g}.pkl") or files.get(f"basicmodel_{g[0]}_lbs_10_207_0_v1.1.0.pkl")
             or files.get(f"basicmodel_{g}_lbs_10_207_0_v1.1.0.pkl"))
        if f:
            dst = os.path.join(out, "smpl", f"SMPL_{G}.pkl")
            shutil.copy2(f, dst)
            print(f"SMPL {g}: {os.path.basename(f)}")
            if g == "neutral" and sha(dst) != SHA_NEUTRAL_PAPER:
                print("note: this SMPL_NEUTRAL.pkl is the public v1.1.0 file, not the one behind FAB's paper numbers "
                      "(expected; it doesn't matter for AR27)")
        elif g == "neutral":
            sys.exit(f"FAILED: no neutral SMPL model in {src} (is it 'SMPL for Python v1.1.0'?)")
        else:
            print(f"SMPL {g}: not found (only FAB's benchmarks need it)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", required=True, help="FAB_HOME (body_models goes under it)")
    ap.add_argument("--helpers", action="store_true")
    ap.add_argument("--smpl", help="the unpacked SMPL download")
    ap.add_argument("--manual-dir", help="folder to look in for a hand-downloaded data.tar.gz (if the download is blocked)")
    a = ap.parse_args()
    out = os.path.join(a.home, "body_models")
    if a.helpers:
        helpers(out, a.manual_dir)
    if a.smpl:
        smpl(a.smpl, out)
    print("body models in", out)


if __name__ == "__main__":
    ar27_net.guard(main)
