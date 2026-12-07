"""Where the 3D preview finds the user's Skyrim bodies: like BodySlide, the user points AR27 at the game's Data folder
and (optionally) their mod manager's mods folder. Files are looked up the way the game sees them:
  1. MO2 mods folder, in the profile's load order (modlist.txt: enabled mods, first line = highest priority),
  2. loose files in Data,
  3. the game's own archives (Skyrim - Patch / Meshes0-1 / Textures0-8 .bsa).
Nothing is copied or shipped: the preview only reads the user's own files.
Settings live in tools/app/config.json: game_data, mo2_mods, mo2_profile."""
import glob
import io
import json
import os

ASSETS = r"meshes\actors\character\character assets"
BODY_FILES = {   # per sex: body, hands, feet, head (the vanilla head mesh; NPC face meshes are per character)
    "female": ["femalebody_1.nif", "femalehands_1.nif", "femalefeet_1.nif", "femalehead.nif"],
    "male": ["malebody_1.nif", "malehands_1.nif", "malefeet_1.nif", "malehead.nif"],
}
PREFS = ("game_data", "mo2_mods", "mo2_profile")


def guess():
    """Likely settings on this PC (Nolvus instances, a default Steam install), or {}."""
    for inst in sorted(glob.glob(r"C:\Nolvus\Instances\*")):
        data = os.path.join(inst, "STOCK GAME", "Data")
        mods = os.path.join(inst, "MODS", "mods")
        if os.path.isdir(data):
            prof = os.path.join(inst, "MODS", "profiles", os.path.basename(inst))
            return {"game_data": data, "mo2_mods": mods if os.path.isdir(mods) else "",
                    "mo2_profile": prof if os.path.isdir(prof) else ""}
    for steam in (r"C:\Program Files (x86)\Steam\steamapps\common\Skyrim Special Edition\Data",
                  r"D:\SteamLibrary\steamapps\common\Skyrim Special Edition\Data"):
        if os.path.isdir(steam):
            return {"game_data": steam, "mo2_mods": "", "mo2_profile": ""}
    return {}


def profiles(mods_dir):
    """MO2 profile folders next to a mods folder."""
    root = os.path.join(os.path.dirname(os.path.normpath(mods_dir)), "profiles") if mods_dir else ""
    return sorted(os.path.join(root, d) for d in os.listdir(root)) if root and os.path.isdir(root) else []


def load_prefs(config_path):
    try:
        with open(config_path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    p = {k: cfg.get(k, "") for k in PREFS}
    if not p["game_data"]:
        p.update({k: v for k, v in guess().items() if v})
    return p


def save_prefs(config_path, prefs):
    try:
        with open(config_path, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.update({k: prefs.get(k, "") for k in PREFS})
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


class GameResources:
    def __init__(self, game_data, mo2_mods="", mo2_profile=""):
        self.data, self.mods_dir = game_data or "", mo2_mods or ""
        self.mods = []
        ml = os.path.join(mo2_profile, "modlist.txt") if mo2_profile else ""
        if self.mods_dir and ml and os.path.isfile(ml):
            with open(ml, encoding="utf-8", errors="replace") as f:
                self.mods = [ln[1:].strip() for ln in f if ln.startswith("+")]
        elif self.mods_dir and os.path.isdir(self.mods_dir):    # no profile: BodySlide's output first, then A-Z
            names = sorted(os.listdir(self.mods_dir))
            self.mods = [n for n in names if "bodyslide output" in n.lower()] + names
        self._bsa = None

    def _bsa_index(self):
        if self._bsa is None:
            import bsa_extract as bx
            self._bsa = {}
            arcs = sorted(glob.glob(os.path.join(self.data, "Skyrim - *.bsa")),
                          key=lambda p: (0 if "patch" in p.lower() else 1, p))    # the patch archive wins
            for arc in arcs:
                low = os.path.basename(arc).lower()
                if not any(k in low for k in ("meshes", "textures", "patch", "animations")):
                    continue
                try:
                    with open(arc, "rb") as f:
                        recs, cd, emb = bx.read_index(f)
                    for r in recs:
                        self._bsa.setdefault(r[0].lower(), (arc, r, cd, emb))
                except (OSError, ValueError):
                    continue
        return self._bsa

    def find(self, rel):
        """(bytes, where it came from) for a game path like 'textures\\actors\\...dds', or (None, '')."""
        if os.path.isabs(rel) and os.path.isfile(rel):     # a full path (a custom race's meshes picked on import)
            with open(rel, "rb") as f:
                return f.read(), "your file"
        rel = rel.replace("/", "\\").lstrip("\\")
        if rel.lower().startswith("data\\"):
            rel = rel[5:]
        for m in self.mods:
            p = os.path.join(self.mods_dir, m, rel)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return f.read(), f"mod: {m}"
        if self.data:
            p = os.path.join(self.data, rel)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    return f.read(), "Data (loose)"
            hit = self._bsa_index().get(rel.lower())
            if hit:
                import bsa_extract as bx
                arc, rec, cd, emb = hit
                with open(arc, "rb") as f:
                    data, _ = bx.read_file(f, rec, cd, emb)
                return data, os.path.basename(arc)
        return None, ""

    def body_parts(self, sex):
        """[(file name, nif bytes, source)] for the body, hands, feet and head of that sex (missing ones left out)."""
        out = []
        for fn in BODY_FILES["female" if sex == "female" else "male"]:
            data, src = self.find(os.path.join(ASSETS, fn))
            if data:
                out.append((fn, data, src))
        return out

    def texture(self, rel, max_size=1024):
        """A PIL RGBA image for a texture path (scaled down to max_size), or None."""
        if not rel:
            return None
        data, _ = self.find(rel)
        if not data:
            return None
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            im.load()
            im = im.convert("RGBA")
            if max(im.size) > max_size:
                im = im.resize((max_size, max_size * im.size[1] // im.size[0]))
            return im
        except Exception:  # noqa: BLE001
            return None
