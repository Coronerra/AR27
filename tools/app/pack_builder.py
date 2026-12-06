"""OStim pack builder: finished AR27 single-scene packs -> one real OStim pack with its own hub and series.

    Main hub ─┬─ Series 1: scene 1 ── scene 2 ── scene 3
              ├─ Series 2: scene 1 ── scene 2
              └─ Series 3: scene 1

The pack gets its own name (ids are prefixed with it, so nothing clashes with AR27 test packs or other packs) and
its own hub, hanging off OStim's standing idle for each cast the series play for. In the hub, every series shows its
first scene's icon. In a scene, the next scene's icon goes forward, Back (arrow) goes to the scene before (or to
the hub from scene 1) and, if wanted, the last scene has 'Back to the start' (to the series' first scene).
No climax / orgasm trigger (request, 2026-12-01): AR27 packs stay non-adult (FAB's licence, the README, the WARNING).

Plan (a dict, saved in the job as "builder"):
    {"hub_icon": path or "",                      # "" = the AR27 icon
     "back_to_start": true,                       # last scene of each series: a 'Back to the start' button
     "series": [{"scenes": [{"source": pack folder or .zip, "scene": scene id in it ("" = its only scene),
                             "name": display name ("" = the source scene's), "icon": path or ""}]}]}
A scene's icon defaults to the icon its source pack used for it. The same icon (same picture) used for several
scenes is packed once and shared.

Output (mod folder <output>/<pack name>):
    meshes/actors/character/animations/<scene id>/<scene id>_1M.hkx ... + FNIS_<scene id>_List.txt
    meshes/actors/character/behaviors/FNIS_<scene id>_Behavior.hkx      (one per scene, as AR27 test packs:
                                                                           the layout proven in game)
    SKSE/Plugins/OStim/scenes/<prefix>/<prefix>_hub_<cast>.json + <scene id>.json
    SKSE/Plugins/OStimNet/animationsDescriptions/<prefix>.json        (when any scene has a description)
    Interface/OStim/icons/<prefix>/icon<n>.dds                          (shared icons, 128x128 DXT5)
    README_AR27_OStim.txt, meta.ini, pack_plan.json; and <pack name>.zip next to the folder
"""
import copy
import glob
import hashlib
import json
import os
import re
import shutil
import zipfile

import ostim_pack

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ICON = os.path.join(HERE, "assets", "ar27_pack.dds")
MAX_SCENES = 200
ICON_BACK, ICON_START = "OStim/symbols/arrow_left", "OStim/symbols/return"


def new_plan():
    return {"hub_icon": "", "back_to_start": True, "series": [{"scenes": [blank_scene()]}]}


def blank_scene():
    return {"source": "", "scene": "", "name": "", "icon": ""}


def prefix_for(name):
    """Id prefix from the pack name: letters / digits / _; never starting with 'OStim' (OStim reserves it)."""
    p = ostim_pack.safe_id(name or "")
    if not p:
        raise ValueError("Give the pack a name (Mod name).")
    if p.lower().startswith("ostim"):
        p = "P_" + p
    if p[0].isdigit():
        p = "P" + p
    return p[:40]


# ---------- reading a finished AR27 scene pack ----------

def _pack_root(src, work):
    """A pack folder, or a .zip extracted into work. Returns the folder holding SKSE/ and meshes/."""
    if os.path.isdir(src):
        root = src
    elif src.lower().endswith(".zip") and os.path.isfile(src):
        key = hashlib.md5((os.path.abspath(src) + str(os.path.getmtime(src))).encode()).hexdigest()[:10]
        root = os.path.join(work, "packs", key)
        if not os.path.isdir(root):
            os.makedirs(root)
            with zipfile.ZipFile(src) as z:
                for m in z.namelist():                      # never write outside the folder
                    if m.startswith("/") or ".." in m.replace("\\", "/").split("/"):
                        raise ValueError(f"{os.path.basename(src)}: unsafe path in the zip ({m})")
                z.extractall(root)
    else:
        raise ValueError(f"Not a pack folder or .zip: {src}")
    # a zip may hold the mod folder itself
    if not os.path.isdir(os.path.join(root, "SKSE")):
        subs = [d for d in glob.glob(os.path.join(root, "*")) if os.path.isdir(os.path.join(d, "SKSE"))]
        if len(subs) == 1:
            root = subs[0]
    return root


def _ci(path):
    """Case-insensitive path lookup (mods mix 'Interface' / 'interface'); None if missing."""
    if os.path.exists(path):
        return path
    head, tail = os.path.split(path)
    head = _ci(head) if head and not os.path.exists(head) else head
    if not head or not os.path.isdir(head):
        return None
    for n in os.listdir(head):
        if n.lower() == tail.lower():
            return os.path.join(head, n)
    return None


def read_pack(src, work):
    """The scenes in a finished AR27 scene pack (an AR27 OStim test pack or an earlier builder pack).
    Returns [{"id", "name", "length", "actors", "tags", "anims": [(event, hkx path)], "description", "icon_file",
    "casts", "root"}]. Hubs (scenes without their own animation files) are skipped."""
    root = _pack_root(src, work)
    scene_files = glob.glob(os.path.join(root, "SKSE", "Plugins", "OStim", "scenes", "**", "*.json"), recursive=True)
    if not scene_files:
        raise ValueError(f"{os.path.basename(src)}: no OStim scenes in it (SKSE/Plugins/OStim/scenes).")
    lists = {}
    for lst in glob.glob(os.path.join(root, "meshes", "actors", "character", "animations", "*", "FNIS_*_List.txt")):
        with open(lst, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = re.match(r"\s*b\s+(-\S+\s+)?(\S+)\s+(\S+\.hkx)\s*$", line, re.IGNORECASE)
                if m:
                    lists[m.group(2).lower()] = os.path.join(os.path.dirname(lst), m.group(3))
    descs = {}
    for d in glob.glob(os.path.join(root, "SKSE", "Plugins", "OStimNet", "animationsDescriptions", "*.json")):
        try:
            with open(d, encoding="utf-8-sig") as f:
                descs.update({k.lower(): v for k, v in json.load(f).items() if isinstance(v, str)})
        except (OSError, ValueError):
            pass
    out = []
    for sf in sorted(scene_files):
        try:
            with open(sf, encoding="utf-8-sig") as f:
                sc = json.load(f)
        except (OSError, ValueError):
            continue
        sid = os.path.splitext(os.path.basename(sf))[0]
        anim = ((sc.get("speeds") or [{}])[0] or {}).get("animation", "")
        n = len(sc.get("actors") or [])
        anims = [(f"{anim}_{i}", lists.get(f"{anim}_{i}".lower())) for i in range(n)]
        if not n or not all(p and os.path.isfile(p) for _, p in anims):
            continue                                      # a hub or a scene whose files aren't in this pack
        icon_file = None
        for nav in sc.get("navigations") or []:
            if nav.get("origin") and nav.get("icon"):
                icon_file = _ci(os.path.join(root, "Interface", "OStim", "icons", *nav["icon"].split("/")) + ".dds")
                break
        sexes = [a.get("intendedSex", "any") for a in sc["actors"]]
        out.append({"id": sid, "name": re.sub(r"\s*\[AR27\]$", "", sc.get("name") or sid), "length": sc.get("length", 10.0),
                    "actors": sc["actors"], "tags": sc.get("tags") or [], "anims": anims,
                    "description": descs.get(sid.lower(), ""), "icon_file": icon_file,
                    "casts": ostim_pack.cast_codes(sexes), "root": root})
    if not out:
        raise ValueError(f"{os.path.basename(src)}: no scene with its animation files found. The builder takes "
                         "finished AR27 OStim packs (made by AR27's OStim pack or Camera angles tab, or an earlier "
                         "builder pack).")
    return out


def pick_scene(scenes, scene_id):
    if scene_id:
        for s in scenes:
            if s["id"].lower() == scene_id.lower():
                return s
        raise ValueError(f"Scene {scene_id} isn't in that pack (it has: {', '.join(s['id'] for s in scenes)}).")
    if len(scenes) > 1:
        raise ValueError(f"That pack has {len(scenes)} scenes ({', '.join(s['name'] for s in scenes)}): choose one.")
    return scenes[0]


# ---------- building ----------

def _scene_ids(prefix, series):
    """<prefix>_<series>_<scene>, 1-based: MyPack_1_1, MyPack_1_2, MyPack_2_1..."""
    return [[f"{prefix}_{si + 1}_{ki + 1}" for ki in range(len(s["scenes"]))] for si, s in enumerate(series)]


def check(plan, work):
    """Read every scene and check the plan. Returns (resolved [[scene dict + plan entry]], problems [text])."""
    problems, resolved = [], []
    series = plan.get("series") or []
    if not series or not any(s.get("scenes") for s in series):
        problems.append("Add at least one scene.")
    total = sum(len(s.get("scenes") or []) for s in series)
    if total > MAX_SCENES:
        problems.append(f"{total} scenes: at most {MAX_SCENES} per pack.")
    for si, s in enumerate(series):
        row = []
        for ki, e in enumerate(s.get("scenes") or []):
            where = f"Series {si + 1}, scene {ki + 1}"
            if not e.get("source"):
                problems.append(f"{where}: drop in a finished scene pack (or remove the empty box).")
                row.append(None)
                continue
            try:
                sc = pick_scene(read_pack(e["source"], work), e.get("scene", ""))
            except (ValueError, OSError, zipfile.BadZipFile) as ex:
                problems.append(f"{where}: {ex}")
                row.append(None)
                continue
            if e.get("icon") and not os.path.isfile(e["icon"]):
                problems.append(f"{where}: icon not found ({e['icon']}).")
            row.append(dict(sc, entry=e))
        ok = [r for r in row if r]
        if ok:
            common = set(ok[0]["casts"])
            for r in ok[1:]:
                common &= set(r["casts"])
            if not common:
                desc = "; ".join(f"scene {ki + 1}: {'/'.join(r['casts'])}" for ki, r in enumerate(row) if r)
                problems.append(f"Series {si + 1}: its scenes are for different casts ({desc}). Every scene in a "
                                "series needs the same actors (OStim can't move between them otherwise); start a "
                                "new series for the others.")
        resolved.append(row)
    if plan.get("hub_icon") and not os.path.isfile(plan["hub_icon"]):
        problems.append(f"Hub icon not found ({plan['hub_icon']}).")
    return resolved, problems


class _Icons:
    """Icons packed once per picture: icon<n>.dds under Interface/OStim/icons/<prefix>/, referenced <prefix>/icon<n>."""

    def __init__(self, out_mod, prefix, work):
        self.dir = os.path.join(out_mod, "Interface", "OStim", "icons", prefix)
        self.prefix, self.work, self.by_hash, self.n = prefix, work, {}, 0
        os.makedirs(self.dir, exist_ok=True)
        os.makedirs(work, exist_ok=True)

    def ref(self, path):
        path = path or DEFAULT_ICON
        tmp = os.path.join(self.work, "icon_tmp.dds")
        if path.lower().endswith(".dds"):
            import dds
            try:
                dds.read_dds(path)                     # readable: keep the file as it is
                shutil.copy2(path, tmp)
            except ValueError:
                dds.to_icon_dds(path, tmp)
        else:
            import dds
            dds.to_icon_dds(path, tmp)
        with open(tmp, "rb") as f:
            h = hashlib.md5(f.read()).hexdigest()
        if h not in self.by_hash:
            self.n += 1
            shutil.move(tmp, os.path.join(self.dir, f"icon{self.n}.dds"))
            self.by_hash[h] = f"{self.prefix}/icon{self.n}"
        else:
            os.remove(tmp)
        return self.by_hash[h]


def build(plan, output_dir, pack_name, hkxc, log=print):
    """Build the pack. Returns {"mod_dir", "zip", "scenes": n, "series": n, "icons": n, "hubs": [...]}."""
    prefix = prefix_for(pack_name)
    title = (pack_name or prefix).strip()
    mod = re.sub(r'[<>:"/\\|?*]', "_", title).strip()
    out_mod = os.path.join(output_dir, mod)
    work = os.path.join(output_dir, "_vid2hkx_work", f"builder_{prefix}")
    os.makedirs(work, exist_ok=True)
    resolved, problems = check(plan, work)
    if problems:
        raise ValueError("The pack can't be built yet:\n- " + "\n- ".join(problems))
    resolved = [[r for r in row if r] for row in resolved]
    resolved = [row for row in resolved if row]
    if os.path.isdir(out_mod):                            # rebuild from scratch (no stale scenes from an old plan)
        for sub in ("meshes", "SKSE", "Interface"):
            p = os.path.join(out_mod, sub)
            if os.path.isdir(p):
                shutil.rmtree(p)
    os.makedirs(out_mod, exist_ok=True)
    ids = _scene_ids(prefix, [{"scenes": row} for row in resolved])
    icons = _Icons(out_mod, prefix, work)
    hub_icon = icons.ref(plan.get("hub_icon") or "")
    scene_dir = os.path.join(out_mod, "SKSE", "Plugins", "OStim", "scenes", prefix)
    os.makedirs(scene_dir, exist_ok=True)

    def convert(x, h):
        ostim_pack._hkxc(hkxc, x, h, "amd64")

    hubs_written, descs, readme_rows = {}, {}, []
    for si, row in enumerate(resolved):
        casts = sorted(set.intersection(*[set(r["casts"]) for r in row]), key=lambda c: (-c.count("M"), c))
        hubs = []
        for c in casts:
            hub = write_hub(out_mod, scene_dir, prefix, title, c, hub_icon)
            if hub:
                hubs.append(hub)
                hubs_written[c] = hub
        if not hubs:
            log(f"series {si + 1}: OStim has no standing idle for {'/'.join(casts)}: start its first scene by id "
                f"({ids[si][0]})")
        for ki, r in enumerate(row):
            sid = ids[si][ki]
            e = r["entry"]
            name = (e.get("name") or "").strip() or r["name"]
            sexes = [a.get("intendedSex", "any") for a in r["actors"]]
            files = [ostim_pack.actor_file(sid, ai, s) for ai, s in enumerate(sexes)]
            ostim_pack.write_anims(out_mod, sid, [p for _, p in r["anims"]], files, convert, work,
                                   f"{title}, series {si + 1} scene {ki + 1}, from {r['id']}")
            icon = icons.ref(e.get("icon") or r["icon_file"] or "")
            navs = []
            if ki == 0:
                navs += [{"origin": h, "description": name, "icon": icon} for h in hubs]
                navs += [{"destination": h, "description": "Back", "icon": ICON_BACK, "priority": -1000}
                         for h in hubs]
            else:
                navs.append({"origin": ids[si][ki - 1], "description": name, "icon": icon})
                navs.append({"destination": ids[si][ki - 1], "description": "Back", "icon": ICON_BACK,
                             "priority": -1000})
            if ki == len(row) - 1 and ki > 0 and plan.get("back_to_start", True):
                navs.append({"destination": ids[si][0], "description": "Back to the start", "icon": ICON_START,
                             "priority": -900})
            actors = copy.deepcopy(r["actors"])
            tags = [t for t in r["tags"] if t not in ("ar27",)] + ["ar27", "ar27pack"]
            scene = {"name": name, "modpack": prefix, "length": round(float(r["length"]), 2),
                     "navigations": navs, "speeds": [{"animation": sid}], "actors": actors,
                     "tags": list(dict.fromkeys(tags))}
            with open(os.path.join(scene_dir, f"{sid}.json"), "w", encoding="utf-8") as f:
                json.dump(scene, f, indent=4)
            if r["description"]:
                descs[sid] = r["description"]
            readme_rows.append(f"  {sid}: {name}  (from {r['id']}, {', '.join(r['casts'])})")
            log(f"series {si + 1} scene {ki + 1}: {sid} = {name} (from {r['id']})")
        readme_rows.append("")
    if descs:
        d = os.path.join(out_mod, "SKSE", "Plugins", "OStimNet", "animationsDescriptions")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{prefix}.json"), "w", encoding="utf-8") as f:
            json.dump(descs, f, indent=4, ensure_ascii=False)
    n_scenes = sum(len(r) for r in resolved)
    readme = [title, "=" * len(title), "",
              f"OStim pack built with AR27's pack builder: {len(resolved)} series, {n_scenes} scenes, "
              f"{icons.n} icons.",
              "In game: start an OStim scene with these actors; from the standing idle pick this pack's icon, then a "
              "series. In a scene, the next scene's icon moves on, Back goes one scene back (from the first scene: "
              "to the pack's menu)" + (", and the last scene has 'Back to the start'." if plan.get("back_to_start",
                                                                                                  True) else "."),
              "Hubs: " + (", ".join(sorted(hubs_written.values())) or "none (no standing idle for these casts)"),
              "", "Scenes:", *readme_rows,
              "Install: install this folder with your mod manager, then RUN PANDORA (or Nemesis) and restart.",
              "Requires: Skyrim SE/AE, OStim Standalone (OStim NG), XP32 Maximum Skeleton (XPMSSE), Pandora/Nemesis.",
              "Clothes stay on (noStrip) as in the AR27 scenes it was built from. Spacing: use OStim's Align menu."]
    with open(os.path.join(out_mod, "README_AR27_OStim.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(readme) + "\n")
    with open(os.path.join(out_mod, "meta.ini"), "w", encoding="utf-8") as f:
        f.write(f"[General]\ngameName=SkyrimSE\nmodid=0\nversion=\ncomments=OStim pack built with AR27 ({prefix})\n")
    with open(os.path.join(out_mod, "pack_plan.json"), "w", encoding="utf-8") as f:
        # privacy (2026-12-06): each source pack's own name only, never its path (it held the Windows user name)
        safe = json.loads(json.dumps(plan))
        for ser in safe.get("series", []):
            for sc in ser.get("scenes", []):
                for k in ("source", "icon"):
                    if sc.get(k):
                        sc[k] = os.path.basename(os.path.normpath(str(sc[k])))
        if safe.get("hub_icon"):
            safe["hub_icon"] = os.path.basename(os.path.normpath(str(safe["hub_icon"])))
        json.dump({"pack_name": title, **safe}, f, indent=2)
    log(f"pack '{title}' -> {out_mod}: {len(resolved)} series, {n_scenes} scenes, {icons.n} icons, hubs "
        f"{', '.join(sorted(hubs_written.values())) or 'none'}")
    z = ostim_pack.make_mod_zip(out_mod, log)
    return {"mod_dir": out_mod, "zip": z, "scenes": n_scenes, "series": len(resolved), "icons": icons.n,
            "hubs": sorted(hubs_written.values()), "prefix": prefix}


def write_hub(out_mod, scene_dir, prefix, title, combo, icon):
    """The pack's own hub for one cast (<prefix>_hub_<cast>) off OStim's standing idle. None if OStim has no
    standing idle for the cast."""
    idle = ostim_pack.OSTIM_STANDING_IDLE.get(combo)
    if not idle:
        return None
    hub = f"{prefix}_hub_{combo}"
    hub_json = {
        "name": title,
        "modpack": prefix,
        "length": 2.0,
        "speeds": [{"animation": idle}],
        "navigations": [{"origin": idle, "description": title, "icon": icon, "priority": 0},
                        {"destination": idle, "description": "Return", "icon": "OStim/symbols/return",
                         "priority": -1000}],
        "tags": ["idle"],
        "actors": [{"intendedSex": "male" if c == "M" else "female", "tags": ["standing"],
                    "feetOnGround": True, "noStrip": True} for c in combo],
        "noRandomSelection": True,
    }
    with open(os.path.join(scene_dir, f"{hub}.json"), "w", encoding="utf-8") as f:
        json.dump(hub_json, f, indent=4)
    return hub
