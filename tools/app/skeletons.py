"""Which skeleton an animation is made for (Animation / OAR tabs): the human XPMSSE skeleton, the game's beasts, or a
custom race's skeleton. Beast and custom skeletons are read from the user's own game or files (nothing is shipped)
and converted once to XML (hkxc) into tools/app/cache/skeletons/.

retarget.load_skeleton_rest() renames bones to the human names wherever the name stem matches, so retargeting works
on any biped whose bones follow the game's 'NPC ...' naming (the werewolf and vampire lord do). Bones a skeleton has
that a human doesn't (tails, ears, wings) keep their rest pose."""
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "skeletons")

PROFILES = {
    "human": dict(label="Human (XPMSSE)", skeleton=None, anim_dir=r"meshes\actors\character\animations",
                  per_sex=True, meshes=None),
    "werewolf": dict(label="Werewolf / werebear", skeleton=r"meshes\actors\werewolfbeast\character assets\skeleton.hkx",
                     anim_dir=r"meshes\actors\werewolfbeast\animations", per_sex=False,
                     meshes=[r"meshes\actors\werewolfbeast\character assets\malebodywerewolf_1.nif",
                             r"meshes\actors\werewolfbeast\character assets\maleheadwerewolff.nif",
                             r"meshes\actors\werewolfbeast\character assets\eyesmalewerewolfbeast.nif",
                             r"meshes\actors\werewolfbeast\character assets\mouth\mouthmalebeastwerewolf.nif"],
                     alt_meshes={"werebear": [r"meshes\actors\dlc02\werebear\werebear.nif"]}),
    "vampirelord": dict(label="Vampire lord", skeleton=r"meshes\actors\vampirelord\character assets\skeleton.hkx",
                        anim_dir=r"meshes\actors\vampirelord\animations", per_sex=False,
                        meshes=[r"meshes\actors\vampirelord\character assets\vampirelord.nif"],
                        alt_meshes={"female": [r"meshes\actors\vampirelord\character assets\vampirelordfemale.nif"]}),
    "custom": dict(label="Custom skeleton...", skeleton=None, anim_dir="", per_sex=False, meshes=None),
}
ORDER = ["human", "werewolf", "vampirelord", "custom"]


def profile(job):
    return (job.get("skeleton") or {}).get("profile") or "human"


def is_beast(job):
    return profile(job) != "human"


def custom_anim_dir(skel_path):
    """A custom race's animations folder from its skeleton's path: ...\\meshes\\actors\\<race>\\character assets\\
    skeleton.hkx -> meshes\\actors\\<race>\\animations (relative, as a mod lays it out)."""
    p = os.path.normpath(skel_path).replace("/", "\\")
    low = p.lower()
    i = low.find("\\meshes\\")
    rel = p[i + 1:] if i >= 0 else p
    parts = rel.split("\\")
    if len(parts) >= 3 and parts[-2].lower() == "character assets":
        return "\\".join(parts[:-2] + ["animations"])
    return "\\".join(parts[:-1] + ["animations"])


def anim_dir(job):
    p = profile(job)
    if p == "custom":
        sk = job.get("skeleton") or {}
        return sk.get("anim_dir") or custom_anim_dir(sk.get("path", ""))
    return PROFILES[p]["anim_dir"]


def _to_xml(hkx_bytes_or_path, name, hkxc):
    os.makedirs(CACHE, exist_ok=True)
    xml = os.path.join(CACHE, name + ".xml")
    if isinstance(hkx_bytes_or_path, bytes):
        hk = os.path.join(CACHE, name + ".hkx")
        with open(hk, "wb") as f:
            f.write(hkx_bytes_or_path)
    else:
        hk = hkx_bytes_or_path
    subprocess.run([hkxc, "convert", "-i", hk, "-o", xml, "-v", "xml"], capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.exists(xml):
        raise ValueError(f"Couldn't read the skeleton {os.path.basename(hk)} (hkxc conversion failed).")
    return xml


def skeleton_xml(job, cfg, res=None):
    """The XML of the job's skeleton: the human reference, a beast's from the user's game (needs res, a
    gameres.GameResources), or the custom file (.hkx converted, .xml used as is)."""
    p = profile(job)
    if p == "human":
        return cfg["skeleton_xml"]
    if p == "custom":
        path = (job.get("skeleton") or {}).get("path", "")
        if not path or not os.path.exists(path):
            raise ValueError("Pick the custom race's skeleton.hkx (Skeleton: Custom skeleton...).")
        if path.lower().endswith(".xml"):
            return path
        name = "custom_" + str(abs(hash(os.path.abspath(path).lower())))[:10]
        return _to_xml(path, name, cfg["hkxc"])
    xml = os.path.join(CACHE, p + ".xml")
    if os.path.exists(xml):
        return xml
    if res is None:
        raise ValueError("Beast skeletons are read from your game: set your game folders first (Studio -> 3D "
                         "preview -> Game folders...).")
    data, _ = res.find(PROFILES[p]["skeleton"])
    if not data:
        raise ValueError(f"The {PROFILES[p]['label']} skeleton isn't in your game files "
                         f"({PROFILES[p]['skeleton']}).")
    return _to_xml(data, p, cfg["hkxc"])


def mesh_files(job_or_profile, variant=""):
    """The preview meshes for a beast (a list of game paths), or None for humans (gameres.BODY_FILES)."""
    p = job_or_profile if isinstance(job_or_profile, str) else profile(job_or_profile)
    pr = PROFILES.get(p) or {}
    if variant and variant in (pr.get("alt_meshes") or {}):
        return pr["alt_meshes"][variant]
    return pr.get("meshes")
