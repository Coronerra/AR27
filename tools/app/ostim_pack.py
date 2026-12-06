"""OStim NG test packs: packaging shared by the video converter (two-person scenes) and the
"test pack from .hkx files" tool (modders checking animations they made elsewhere).

A pack is a mod folder that works after Pandora (or Nemesis) runs:
  meshes/actors/character/animations/<pack>/<pack>_A<i>.hkx + FNIS_<pack>_List.txt   (one animation per actor)
  meshes/actors/character/behaviors/FNIS_<pack>_Behavior.hkx    (without it Pandora skips the list; see
                                                                  tools/fnis_behavior.py)
  SKSE/Plugins/OStim/scenes/AR27/<pack>.json + AR27_hub_<cast>.json   (scene + the AR27 test hub)
  Interface/OStim/icons/OStim/ar27_pack.dds                      (the hub's menu icon)
Test packs are non-adult: clothes stay on (noStrip) and the scene is tagged "platonic" (OStimNet intent).
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fnis_behavior  # noqa: E402

# OStim's own standing idle per cast (actors in OStim order: males first). The AR27 hub hangs off it.
OSTIM_STANDING_IDLE = {
    "M": "OStim1PStandingM", "F": "OStim1PStandingF",
    "MF": "OStim2PStandingApartMF", "MM": "OStim2PStandingApartMM", "FF": "OStim2PStandingCloseFF",
    **{c: f"OStim3PStanding{c}" for c in ("MMM", "MMF", "MFF", "FFF")},
    **{c: f"OStim4PStanding{c}" for c in ("MMMM", "MMMF", "MMFF", "MFFF", "FFFF")},
    **{c: f"OStim5PStanding{c}" for c in ("MMMMF", "MFFFF")},
}
MAX_ACTORS = 5


def safe_id(s):
    """Scene / animation id: letters, digits and underscores only."""
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_]", "_", s)).strip("_")


def actor_file(pack, index, sex):
    """File name for OStim actor <index> (0-based): <pack>_<actor number, 1-based><M|F|A>.hkx, e.g. _1M, _2F
    (A = any sex, test packs only), so anyone can see who is who (the test-pack tool reads it back)."""
    return f"{pack}_{index + 1}{dict(male='M', female='F').get(sex, 'A')}.hkx"


ACTOR_FILE_RE = re.compile(r"_(\d)([MFA])\.hkx$", re.IGNORECASE)


def sex_from_filename(path):
    """'..._2F.hkx' -> (2, "female"); None if the name doesn't say."""
    m = ACTOR_FILE_RE.search(os.path.basename(path))
    return (int(m.group(1)), {"M": "male", "F": "female", "A": "any"}[m.group(2).upper()]) if m else None


def cast_code(sexes):
    return "".join("M" if s == "male" else "F" for s in sexes)


def cast_codes(sexes, any_sex=None):
    """Every cast (OStim order: men first) the scene can play for. An actor marked "any" (or sex "any") fits
    either, so a scene with actor 2 = any appears under both the MF and the MM hub."""
    import itertools
    any_sex = any_sex or [False] * len(sexes)
    opts = [("M", "F") if (a or s == "any") else (("M",) if s == "male" else ("F",)) for s, a in zip(sexes, any_sex)]
    return sorted({"".join(sorted(c, key=lambda x: x != "M")) for c in itertools.product(*opts)},
                  key=lambda c: (-c.count("M"), c))


def write_hub(out_mod, scene_dir, combo):
    """AR27 test hub (AR27_hub_<cast>) off OStim's standing idle + the icon. Same id and content in every AR27
    pack, so all AR27 test scenes gather under one icon. Returns the hub id, or None for a cast with no idle."""
    idle = OSTIM_STANDING_IDLE.get(combo)
    if not idle:
        return None
    hub = f"AR27_hub_{combo}"
    hub_json = {
        "name": "AR27 test scenes",
        "modpack": "AR27",
        "length": 2.0,
        "speeds": [{"animation": idle}],
        "navigations": [{"origin": idle, "description": "AR27 test scenes", "icon": "OStim/ar27_pack",
                         "priority": 0},
                        {"destination": idle, "description": "Return", "icon": "OStim/symbols/return",
                         "priority": -1000}],
        "tags": ["idle"],
        "actors": [{"intendedSex": "male" if c == "M" else "female", "tags": ["standing"],
                    "feetOnGround": True, "noStrip": True} for c in combo],
        "noRandomSelection": True,
    }
    with open(os.path.join(scene_dir, f"{hub}.json"), "w", encoding="utf-8") as f:
        json.dump(hub_json, f, indent=4)
    icon_dir = os.path.join(out_mod, "Interface", "OStim", "icons", "OStim")
    os.makedirs(icon_dir, exist_ok=True)
    # pre-built 128x128 DXT5 from assets/ar27_pack.png (same format as other OStim pack icons)
    shutil.copy2(os.path.join(HERE, "assets", "ar27_pack.dds"), os.path.join(icon_dir, "ar27_pack.dds"))
    return hub


def intent_tags(intent):
    """The user's OStimNet intent text -> scene tags (lowercase; commas separate several). Blank = none."""
    return [t for t in (x.strip().lower() for x in (intent or "").split(",")) if t]


def write_anims(out_mod, pack, hkx_files, files, convert, work, source_note):
    """One scene's animations: meshes/actors/character/animations/<pack>/<files[i]> (copied from hkx_files[i]) +
    FNIS_<pack>_List.txt (events <pack>_0, _1, ...) + behaviors/FNIS_<pack>_Behavior.hkx (Pandora needs it).
    Shared by test packs and the pack builder. Returns (the .hkx paths written, the behavior file)."""
    anim_dir = os.path.join(out_mod, "meshes", "actors", "character", "animations", pack)
    os.makedirs(anim_dir, exist_ok=True)
    lines = ["Version V1.0", "", f"' {pack} ({source_note})"]
    out_hkx = []
    for ai, src in enumerate(hkx_files):
        dst = os.path.join(anim_dir, files[ai])
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy2(src, dst)
        out_hkx.append(dst)
        # events stay <pack>_<0-based index> (OStim plays <animation>_<actor index>)
        lines.append(f"b -Tn,AVbHumanoidFootIKDisable {pack}_{ai} {files[ai]}")
    with open(os.path.join(anim_dir, f"FNIS_{pack}_List.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    beh_xml = os.path.join(work, f"FNIS_{pack}_Behavior.xml")
    os.makedirs(work, exist_ok=True)
    with open(beh_xml, "w", encoding="ascii", newline="\n") as f:
        f.write(fnis_behavior.behavior_xml(pack, [(f"{pack}_{ai}", files[ai]) for ai in range(len(files))]))
    beh_dir = os.path.join(out_mod, "meshes", "actors", "character", "behaviors")
    os.makedirs(beh_dir, exist_ok=True)
    behavior = os.path.join(beh_dir, f"FNIS_{pack}_Behavior.hkx")
    convert(beh_xml, behavior)
    return out_hkx, behavior


def write_pack(out_mod, pack, title, hkx_files, sexes, length, convert, work, source_note, tags_extra=(),
               readme_extra=(), intent="platonic", description="", any_sex=None):
    """Package finished 64-bit .hkx files (one per actor, OStim actor order) as an OStim test pack.
    convert(src_xml, dst_hkx) turns behavior XML into a 64-bit .hkx (hkxc). Returns a dict of what it wrote.
    intent: OStimNet intent, written as scene tag(s); the user types it (default "platonic"; AR27 never picks
    an adult intent for anyone). description: OStimNet/SkyrimNet scene description (blank = OStimNet's automatic
    one); may use {{scenedata.actors.0}} etc. for actor names. any_sex[i] (or sexes[i] == "any"): actor i can be
    played by either sex (no intendedSex: OStim's default "any"); the scene then hangs off every matching hub."""
    n = len(hkx_files)
    intents = intent_tags(intent)
    description = (description or "").strip()
    any_sex = [bool(a) or s == "any" for a, s in zip(any_sex or [False] * len(sexes), sexes)]
    files = [actor_file(pack, ai, s) for ai, s in enumerate(sexes)]
    out_hkx, behavior = write_anims(out_mod, pack, hkx_files, files, convert, work, source_note)

    scene_dir = os.path.join(out_mod, "SKSE", "Plugins", "OStim", "scenes", "AR27")
    os.makedirs(scene_dir, exist_ok=True)
    codes = cast_codes(sexes, any_sex)
    hubs = [h for h in (write_hub(out_mod, scene_dir, c) for c in codes) if h]
    hub = hubs[0] if hubs else None
    # one entry from (and a Return to) every hub this cast fits; OStim only shows the ones whose actors match
    navs = [{"origin": h, "description": title, "icon": "OStim/ar27_pack"} for h in hubs]
    navs += [{"destination": h, "description": "Return", "icon": "OStim/symbols/return", "priority": -1000}
             for h in hubs]
    scene_json = {
        "name": f"{title} [AR27]",
        "modpack": "AR27",
        "length": round(float(length), 2),
        "navigations": navs,
        "speeds": [{"animation": pack}],
        # noStrip: clothes stay on (test packs are non-adult); this also beats OStim's "always undress at start".
        # intendedSex locks the role to one sex (OStim's "intended sex only"); left out = any sex can play it.
        "actors": [{**({} if a else {"intendedSex": s}), "tags": ["standing"], "feetOnGround": True,
                    "noStrip": True} for s, a in zip(sexes, any_sex)],
        # intent tag(s) for OStimNet (default "platonic": kept out of romantic/lustful/dom/aggressive threads)
        "tags": ["standing", *[t for t in intents if t != "standing"], "ar27", *tags_extra],
    }
    with open(os.path.join(scene_dir, f"{pack}.json"), "w", encoding="utf-8") as f:
        json.dump(scene_json, f, indent=4)
    desc_file = None
    if description:
        # OStim Navigator loads every .json in this folder ({scene id: text}); one file per pack, so AR27 packs
        # never overwrite each other's descriptions.
        desc_dir = os.path.join(out_mod, "SKSE", "Plugins", "OStimNet", "animationsDescriptions")
        os.makedirs(desc_dir, exist_ok=True)
        desc_file = os.path.join(desc_dir, f"{pack}.json")
        with open(desc_file, "w", encoding="utf-8") as f:
            json.dump({pack: description}, f, indent=4, ensure_ascii=False)

    mod = os.path.basename(out_mod)
    where = ("start an OStim scene with these actors, then from the standing idle pick the AR27 icon "
             "('AR27 test scenes') and then this scene." if hub else
             f"OStim has no standing idle for this cast ({', '.join(codes)}), so there is no AR27 menu entry: "
             f"start the scene by its id, {pack}.")
    readme = [mod, "=" * len(mod), "",
              f"OStim test pack made with AR27 on {datetime.date.today()}"
              + ("" if source_note == "made with AR27" else f" ({source_note})") + ".",
              f"Scene id: {pack}   (file: SKSE/Plugins/OStim/scenes/AR27/{pack}.json)",
              "Actors: " + ", ".join(f"actor {a + 1} = {'any sex' if any_sex[a] else s} ({files[a]})"
                                     for a, s in enumerate(sexes)),
              "Plays for: " + ", ".join(codes) + (f" (AR27 menu under: {', '.join(hubs)})" if hubs else ""),
              f"Animations: meshes/actors/character/animations/{pack}/ ({n} .hkx + FNIS list, events "
              f"{pack}_0 .. {pack}_{n - 1}) and behaviors/FNIS_{pack}_Behavior.hkx",
              "OStim puts men first; with two men or two women, OStim lets the player pick their role in game.", "",
              "Install: install this folder with your mod manager, then RUN PANDORA (or Nemesis) and restart.",
              "Requires: Skyrim SE/AE, OStim Standalone (OStim NG), XP32 Maximum Skeleton (XPMSSE), Pandora/Nemesis.",
              "In game: " + where,
              "Spacing: made for slim bodies. If your bodies overlap or stand too far apart, use OStim's Align "
              "menu in game (it is saved for this scene).",
              "Clothes stay on (noStrip). OStimNet intent tag: " + (", ".join(intents) or "none") + ".",
              "OStimNet description: " + (f"SKSE/Plugins/OStimNet/animationsDescriptions/{pack}.json"
                                          if description else "none (OStimNet describes it automatically)."),
              "This is a TEST pack: once the animation works, move the .hkx files and the scene into your own pack.",
              *readme_extra]
    with open(os.path.join(out_mod, "README_AR27_OStim.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(readme) + "\n")
    with open(os.path.join(out_mod, "meta.ini"), "w", encoding="utf-8") as f:
        f.write(f"[General]\ngameName=SkyrimSE\nmodid=0\nversion=\ncomments=AR27 OStim test pack ({pack})\n")
    return {"ostim_scene": pack, "ostim_hub": hub, "ostim_hubs": hubs, "casts": codes, "hkx": {f"A{i}": p for i, p in enumerate(out_hkx)},
            "behavior": behavior, "mod_dir": out_mod, "intent": intents, "description_file": desc_file}


# ---------- install zip ----------

def make_mod_zip(out_mod, log=print):
    """<output folder>/<mod name>.zip with the mod folder's game files, ready for a mod manager (MO2: Install a new
    mod from an archive; Vortex: drag it in). Python's own zipfile. Never the personal files (job.json, the log,
    preview videos: they hold the video's path and frames), even if an older AR27 left them there (request,
    2026-12-05)."""
    import zipfile
    dst = os.path.join(os.path.dirname(out_mod), os.path.basename(out_mod) + ".zip")
    n = 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(out_mod):
            for f in files:
                if f in ("job.json", "vid2hkx_log.txt") or f.lower().endswith(".mp4"):
                    continue
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, out_mod))
                n += 1
    log(f"install zip: {dst} ({n} files)")
    return dst


# ---------- test pack from existing .hkx files ----------

def _hkxc(hkxc, src, dst, fmt):
    r = subprocess.run([hkxc, "convert", "-i", src, "-o", dst, "-v", fmt], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not os.path.isfile(dst):
        raise RuntimeError(f"hkxc couldn't convert {os.path.basename(src)}: "
                           + ((r.stdout or "") + (r.stderr or "")).strip()[-300:])


def is_64bit_hkx(path):
    """Skyrim SE/AE packfile (64-bit pointers). LE (Oldrim) files are 32-bit."""
    with open(path, "rb") as f:
        head = f.read(20)
    if len(head) < 20 or head[:8] != bytes.fromhex("57e0e05710c0c010"):
        raise RuntimeError(f"{os.path.basename(path)} isn't a Havok .hkx packfile")
    return head[16] == 8


def hkx_duration(hkxc, path, work):
    """Animation length in seconds (from the decoded XML); None if it can't be read."""
    xml = os.path.join(work, os.path.basename(path) + ".xml")
    try:
        _hkxc(hkxc, path, xml, "xml")
    except RuntimeError:
        return None
    with open(xml, encoding="utf-8", errors="replace") as f:
        m = re.search(r'<hkparam name="duration">\s*([0-9.]+)', f.read())
    return float(m.group(1)) if m else None


def test_pack_from_hkx(files, sexes, scene_name, output_dir, hkxc, mod_name=None, log=print, intent="platonic",
                       description=""):
    """Build an AR27 OStim test pack from animations made elsewhere: files[i] is actor i's .hkx (SE or LE),
    sexes[i] "male"/"female". Actors are put in OStim order (males first). Returns write_pack's dict."""
    if not 1 <= len(files) <= MAX_ACTORS:
        raise RuntimeError(f"A test pack takes 1 to {MAX_ACTORS} animations (one per actor), got {len(files)}.")
    if len(sexes) != len(files) or any(s not in ("male", "female", "any") for s in sexes):
        raise RuntimeError("Mark every actor male, female or any.")
    for p in files:
        if not os.path.isfile(p):
            raise RuntimeError(f"File not found: {p}")
    scene_name = (scene_name or "").strip() or os.path.splitext(os.path.basename(files[0]))[0]
    pack = safe_id(f"AR27_{scene_name}")
    mod = mod_name or f"AR27 OStim Test - {scene_name}"
    out_mod = os.path.join(output_dir, re.sub(r'[<>:"/\\|?*]', "_", mod).strip())
    work = os.path.join(output_dir, "_vid2hkx_work", pack)
    os.makedirs(work, exist_ok=True)
    order = sorted(range(len(files)), key=lambda i: sexes[i] == "female")    # men (and "any") first, else as given
    if order != list(range(len(files))):
        log("actor order changed to OStim's (males first): " +
            ", ".join(f"{os.path.basename(files[i])} -> actor {a + 1}" for a, i in enumerate(order)))
    ready, lengths = [], []
    for a, i in enumerate(order):
        src = files[i]
        if is_64bit_hkx(src):
            ready.append(src)
            log(f"actor {a + 1} ({sexes[i]}): {os.path.basename(src)} (Skyrim SE .hkx)")
        else:
            dst = os.path.join(work, f"{pack}_A{a}_se.hkx")
            _hkxc(hkxc, src, dst, "amd64")
            ready.append(dst)
            log(f"actor {a + 1} ({sexes[i]}): {os.path.basename(src)} (LE .hkx, converted to SE)")
        d = hkx_duration(hkxc, src, work)
        if d:
            lengths.append(d)
    length = max(lengths) if lengths else 10.0
    if not lengths:
        log("couldn't read the animation length; the scene length is set to 10 s (only matters for auto mode)")
    os.makedirs(out_mod, exist_ok=True)
    res = write_pack(out_mod, pack, scene_name, ready, [sexes[i] for i in order], length,
                     lambda x, h: _hkxc(hkxc, x, h, "amd64"), work,
                     "made with AR27", tags_extra=("testpack",),
                     intent=intent, description=description)
    log(f"test pack '{pack}' -> {out_mod}" + ("" if res["ostim_hub"] else
                                              " (no AR27 menu entry for this cast: start it by id)"))
    res["zip"] = make_mod_zip(out_mod, log)
    return res
