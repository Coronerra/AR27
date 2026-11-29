"""vid2hkx command line: the same engine as the GUI, for scripting, batch runs, and for Claude.

  python vid2hkx_cli.py --video clip.mp4 --out D:\\mods [--bodies male,female] [--target mt_idle.hkx] ...
  python vid2hkx_cli.py --job "D:\\mods\\vid2hkx - clip\\job.json"           # re-run a saved job exactly
  python vid2hkx_cli.py --job job.json --set loop_blend=0 --set tweaks.male.floor=2

Run it with the FAB venv's Python (D:\\vid2hkx\\.venv\\Scripts\\python.exe); vid2hkx.bat does that for you.
Exit code 0 = done, 1 = failed (reason on the last line), 2 = bad arguments.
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="vid2hkx: video -> Skyrim SE animation mod (OAR)")
    ap.add_argument("--job", help="job.json to load (e.g. from a previous run's output folder)")
    ap.add_argument("--video")
    ap.add_argument("--out", dest="output_dir")
    ap.add_argument("--mod-name")
    ap.add_argument("--anim-name")
    ap.add_argument("--bodies", help="male, female or male,female")
    ap.add_argument("--target", dest="target_file", help="game animation to replace, e.g. mt_idle.hkx")
    ap.add_argument("--priority", dest="oar_priority", type=int)
    ap.add_argument("--conditions", dest="oar_conditions", choices=["everyone", "player", "npcs"])
    ap.add_argument("--trim", help="start,end in seconds (end 0 = to the end)")
    ap.add_argument("--no-fingers", action="store_true")
    ap.add_argument("--blender", action="store_true", help="also export LE copies for Blender")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="any job field, dotted for nesting: tweaks.male.floor=2, loop_blend=0, foot_lock=false")
    ap.add_argument("--save-job", help="write the resolved job to this file and exit (no processing)")
    a = ap.parse_args(argv)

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
    if not job.get("video") or not job.get("output_dir"):
        ap.print_usage()
        print("error: --video and --out (or --job) are required")
        return 2

    def progress(i, name, frac):
        print(f"--- step {min(i + 1, len(pipeline.STEPS))}/{len(pipeline.STEPS)}: {name}", flush=True) if frac == 0 else None

    try:
        res = pipeline.Job(job, log=lambda m: print(m, flush=True), progress=progress).run()
        print("RESULT " + json.dumps(res))
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"FAILED: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
