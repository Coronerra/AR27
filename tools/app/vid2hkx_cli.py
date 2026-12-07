"""vid2hkx command line: the same engine as the GUI, for scripting, batch runs, and for Claude.

  python vid2hkx_cli.py --video clip.mp4 --out D:\\mods [--bodies male,female] [--target mt_idle.hkx] ...
  python vid2hkx_cli.py --job "D:\\mods\\_vid2hkx_work\\anim_1a2b3c4d\\job.json"  # re-run a saved job exactly
  python vid2hkx_cli.py --job job.json --set loop_blend=0 --set tweaks.male.floor=2

Run it with the FAB venv's Python (D:\\vid2hkx\\.venv\\Scripts\\python.exe); vid2hkx.bat does that for you.
Exit code 0 = done, 1 = failed (reason on the last line), 2 = bad arguments, 3 = a choice is needed: several
people in the video (pick one with --person ID), or an OStim scene without each person's sex (--sex 0=male,1=female).
The run lists the ids and saves a labelled picture; the re-run reuses the tracking.
OStim scene (1-4 people; more than 2 not advised):  --output ostim --sex 0=male,1=female[,2=skip]
  [--actors 0=1,1=2] [--scene-name "Ballroom dance"]. Files are named <scene>_1M.hkx, _2F.hkx ...
OStim test pack from animations you already have (no video; SE or LE .hkx, one per actor):
  python vid2hkx_cli.py --hkx him.hkx --hkx her.hkx --hkx-sex male,female --scene-name "My dance" --out D:\\mods
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline  # noqa: E402


def parse_value(v):
    try:
        return json.loads(v)
    except ValueError:
        return v


def parse_match(txt):
    """'0=1,1=skip' -> {"0": "1", "1": "skip"} (camera angles: who is who)."""
    return {k.strip(): v.strip().lower() if v.strip().lower() == "skip" else v.strip()
            for k, _, v in (x.partition("=") for x in txt.split(","))}


def main(argv=None):
    ap = argparse.ArgumentParser(description="vid2hkx: video -> Skyrim SE animation mod (OAR)")
    ap.add_argument("--job", help="job.json to load (e.g. from a previous run's work folder)")
    ap.add_argument("--video")
    ap.add_argument("--out", dest="output_dir")
    ap.add_argument("--mod-name")
    ap.add_argument("--anim-name")
    ap.add_argument("--bodies", help="male, female or male,female")
    ap.add_argument("--target", dest="target_file", help="game animation to replace, e.g. mt_idle.hkx")
    ap.add_argument("--priority", dest="oar_priority", type=int)
    ap.add_argument("--conditions", dest="oar_conditions", choices=["everyone", "player", "npcs"])
    ap.add_argument("--trim", help="start,end in seconds (end 0 = to the end)")
    ap.add_argument("--person", type=int, help="multi-person clips: which person to convert (the id the run lists)")
    ap.add_argument("--edit", metavar="FILE", help="edit an animation you already have (.hkx / .xml) instead of "
                                                    "making one from a video: the Studio settings of the job, then "
                                                    "--edit-as animation (plain .hkx, default) or oar")
    ap.add_argument("--edit-as", choices=["animation", "oar", "ostim"])
    ap.add_argument("--output", choices=["animation", "oar", "ostim", "builder", "edit"],
                    help="animation = plain .hkx files; oar = OAR mod (default); ostim = OStim scene; builder = "
                         "OStim pack from finished scene packs (the plan is the job's 'builder' entry; use --job)")
    ap.add_argument("--sex", help="OStim scene: each person by id: male, female or skip, e.g. 0=male,1=female,2=skip")
    ap.add_argument("--any-sex", help="OStim scene: person ids whose role either sex can play, e.g. 1 or 0,1")
    ap.add_argument("--actors", help="OStim scene: actor numbers by id (men first), e.g. 3=1,0=2 (default: men "
                                     "first, left to right)")
    ap.add_argument("--video-b", help="second angle: the same scene from another camera (OStim; same trim)")
    ap.add_argument("--match", help="second angle: who is who, second-video id = first-video id or skip, "
                                    "e.g. 0=1,1=0,2=skip")
    ap.add_argument("--ignore", help="first-video person ids to leave out (unticked), e.g. 2,3,4")
    ap.add_argument("--ignore-b", help="second-video person ids to leave out, e.g. 2")
    for n in (3, 4, 5):
        ap.add_argument(f"--video{n}", help=f"camera angles: camera {n}'s video (needs --video-b; same trim)")
        ap.add_argument(f"--match{n}", help=f"camera angles: who is who in camera {n}, its id = first-video id or "
                                            f"skip, e.g. 0=1,1=0")
        ap.add_argument(f"--ignore{n}", help=f"camera {n}'s person ids to leave out, e.g. 2")
    ap.add_argument("--scene-name", help="OStim scene display name (default: AR27 <animation name>)")
    ap.add_argument("--intent", help='OStim: OStimNet intent tag(s), typed freely (default "platonic")')
    ap.add_argument("--description", help="OStim: scene description for OStimNet/SkyrimNet (default: automatic)")
    ap.add_argument("--hkx", action="append", default=[], metavar="FILE",
                    help="test pack mode: an existing animation, one --hkx per actor (no video needed)")
    ap.add_argument("--hkx-sex", help="test pack mode: each actor's sex in --hkx order: male, female or any")
    ap.add_argument("--no-fingers", action="store_true")
    ap.add_argument("--blender", action="store_true", help="also export LE copies for Blender")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="any job field, dotted for nesting: tweaks.male.floor=2, loop_blend=0, foot_lock=false")
    ap.add_argument("--save-job", help="write the resolved job to this file and exit (no processing)")
    a = ap.parse_args(argv)

    if a.hkx:
        return make_test_pack(a)
    job = pipeline.new_job()
    if a.job:
        with open(a.job, encoding="utf-8-sig") as f:
            job.update(json.load(f))
    for k in ("video", "output_dir", "mod_name", "anim_name", "target_file", "oar_priority", "oar_conditions"):
        if getattr(a, k, None) not in (None, ""):
            job[k] = getattr(a, k)
    if a.bodies:
        job["bodies"] = [b.strip() for b in a.bodies.split(",") if b.strip()]
    if a.trim:
        s, e = (float(x) for x in a.trim.split(","))
        job["trim_start"], job["trim_end"] = s, e
    if a.person is not None:
        job["person"] = a.person
    if a.output:
        job["output"] = a.output
    if a.edit:
        job["source_anim"], job["output"] = a.edit, "edit"
    if a.edit_as:
        job["edit_as"] = a.edit_as
    if a.sex:
        job["person_sex"] = {k.strip(): {"m": "male", "f": "female", "-": "skip"}.get(v.strip().lower(), v.strip().lower())
                             for k, _, v in (x.partition("=") for x in a.sex.split(","))}
    if a.any_sex:
        job["person_any"] = {k.strip(): True for k in a.any_sex.split(",") if k.strip()}
    if a.actors:
        job["person_actor"] = {k.strip(): int(v) for k, _, v in (x.partition("=") for x in a.actors.split(","))}
    if a.video_b:
        job["video_b"] = a.video_b
        job["output"] = "ostim"
    if a.match:
        job["match_b"] = parse_match(a.match)
    if a.ignore:
        job["person_ignore"] = [int(x) for x in a.ignore.split(",") if x.strip()]
    if a.ignore_b:
        job["person_ignore_b"] = [int(x) for x in a.ignore_b.split(",") if x.strip()]
    for n in (3, 4, 5):
        vid, mt, ig = getattr(a, f"video{n}"), getattr(a, f"match{n}"), getattr(a, f"ignore{n}")
        if not (vid or mt or ig):
            continue
        views = job.setdefault("more_views", [])
        while len(views) < n - 2:
            views.append({"video": "", "match": {}, "ignore": []})
        if vid:
            views[n - 3]["video"] = vid
            job["more_cameras"] = True
            job["output"] = "ostim"
        if mt:
            views[n - 3]["match"] = parse_match(mt)
        if ig:
            views[n - 3]["ignore"] = [int(x) for x in ig.split(",") if x.strip()]
    if a.scene_name:
        job["scene_name"] = a.scene_name
    if a.intent is not None:
        job["ostim_intent"] = a.intent
    if a.description is not None:
        job["ostim_description"] = a.description
    if a.no_fingers:
        job["fingers"] = False
    if a.blender:
        job["blender_le"] = True
    for kv in a.set:
        key, _, val = kv.partition("=")
        node = job
        parts = key.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = parse_value(val)
    if a.save_job:
        with open(a.save_job, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=2)
        print("saved", a.save_job)
        return 0
    if job.get("output") == "builder":            # Pack builder: no video (the plan is in the job)
        try:
            res = pipeline.build_pack(job, log=lambda m: print(m, flush=True))
            print("RESULT " + json.dumps(res))
            return 0
        except Exception as e:  # noqa: BLE001
            print(f"FAILED: {e}")
            return 1
    if not (job.get("video") or (job.get("output") == "edit" and (job.get("source_anim") or job.get("edit_actors")))) \
            or not job.get("output_dir"):
        ap.print_usage()
        print("error: --video (or --edit) and --out (or --job) are required")
        return 2

    def progress(i, name, frac):
        print(f"--- step {min(i + 1, len(pipeline.STEPS))}/{len(pipeline.STEPS)}: {name}", flush=True) if frac == 0 else None

    try:
        res = pipeline.Job(job, log=lambda m: print(m, flush=True), progress=progress).run()
        print("RESULT " + json.dumps(res))
        return 0
    except pipeline.NeedSex as e:
        print(f"MARK MALE/FEMALE: {e}")
        for p in e.people:
            print(f"  person id {p['id']} = number {p['label']} in the picture")
        print(f"  picture: {e.preview_png}")
        print("  e.g. --sex " + ",".join(f"{p['id']}=male" if i == 0 else f"{p['id']}=female"
                                         for i, p in enumerate(e.people)))
        return 3
    except pipeline.NeedMatch as e:
        print(f"MATCH CAMERA {e.camera}: {e}")
        for p in e.people:
            print(f"  camera {e.camera} person id {p['id']} = number {p['label']} in the picture")
        print(f"  picture: {e.preview_png}")
        return 3
    except pipeline.NeedPerson as e:
        print(f"PICK A PERSON: {e}")
        for p in e.people:
            print(f"  --person {p['id']}   (number {p['label']} in the picture, {p['coverage']:.0%} of the clip)")
        print(f"  picture: {e.preview_png}")
        return 3
    except Exception as e:  # noqa: BLE001
        print(f"FAILED: {e}")
        return 1


def make_test_pack(a):
    """--hkx mode: package existing animations as an AR27 OStim test pack (ostim_pack.test_pack_from_hkx)."""
    import ostim_pack
    sexes = [x.strip().lower() for x in (a.hkx_sex or "").split(",") if x.strip()]
    sexes = [{"m": "male", "f": "female", "a": "any"}.get(x, x) for x in sexes]
    if not a.output_dir or len(sexes) != len(a.hkx):
        print("error: test pack mode needs --out and one --hkx-sex entry per --hkx (e.g. --hkx-sex male,female)")
        return 2
    try:
        res = ostim_pack.test_pack_from_hkx(a.hkx, sexes, a.scene_name, a.output_dir,
                                            pipeline.load_config()["hkxc"], mod_name=a.mod_name,
                                            log=lambda m: print(m, flush=True),
                                            intent="platonic" if a.intent is None else a.intent,
                                            description=a.description or "")
        print("Install the folder as a mod, then RUN PANDORA (or Nemesis).")
        print("RESULT " + json.dumps(res))
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"FAILED: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
