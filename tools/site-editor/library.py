"""Build the editor's asset library: one .glb per base object, with its textures, and library.json.

    python library.py <Data folder> <library folder> --blender <blender.exe> --addons <Blender user scripts>
        [--also <site folder>]

The library holds game data, so keep it out of the repo. Only what is missing is converted again.
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "sites"))
sys.path.append(HERE)

from archives import Archives, key  # noqa: E402
from esm import Esm, bases, fields, text  # noqa: E402

# palette tab -> (record types, EditorID pattern, most entries)
PALETTE = {
    "rocks": (("STAT", "SCOL"), r"^(RockBoulder|RockS|RockM|RockPile|RockCliff)\w*?\d+$", 40),
    "trees": (("STAT", "TREE"), r"^(TreeBlasted|TreeDead|TreeLog|TreeStump|TreeSapling|DeadShrub|Bramble)\w*\d+$", 50),
    "buildings": (("STAT", "SCOL"), r"^(BldWood\w*(Wall|Floor|Roof|Door)|ShackWall|Shack\w*(Roof|Floor)|"
                                    r"BrickWall|HouseRuin)\w*\d+$", 60),
    "cover": (("STAT", "SCOL", "MSTT"), r"^(Debris|SandBag|Sandbag|Barrier|Fence|Car\w*PostWar|TireStack|Barrel)"
                                        r"\w*\d+$", 60),
}
ENEMIES = r"^(LvlRaider|LvlSuperMutant|LvlFeralGhoul|LvlGunner|LvlSynth)$"


def enemies(esm):
    """EditorID -> form of the leveled actors, which stand in the editor as a figure."""
    out = {}
    for sig, a, z in esm.top_groups():
        if sig != b"NPC_":
            continue
        for _, form, flags, at, size, _ in esm.records(a, z):
            d = dict(fields(esm.data(flags, at, size)))
            name = text(d.get(b"EDID", b""))
            if re.match(ENEMIES, name):
                out[name] = form
    return out


def pick(every, also):
    """[(tab, form, base)] of the palette, plus every base a site already uses."""
    chosen, seen = [], set()
    for tab, (types, pattern, most) in PALETTE.items():
        found = sorted(((b["edid"], f) for f, b in every.items()
                        if b["type"] in types and b["model"] and re.match(pattern, b["edid"])))
        for _, form in found[:most]:
            chosen.append((tab, form, every[form]))
            seen.add(form)
    for site in also:
        with open(os.path.join(site, "objects.json")) as f:
            for k in json.load(f)["bases"]:
                form = int(k, 16)
                if form not in seen and form in every and every[form]["model"]:
                    chosen.append(("site", form, every[form]))
                    seen.add(form)
    return chosen


def materials_of(nif):
    """Material paths named in a mesh."""
    return {m.decode("cp1252") for m in re.findall(rb"(?i)[\w\\/ .\-]+\.bgs?m", nif)} | \
           {m.decode("cp1252") for m in re.findall(rb"(?i)[\w\\/ .\-]+\.bgem", nif)}


def textures_of(data):
    return {t.decode("cp1252") for t in re.findall(rb"(?i)[\w\\/ .\-]+\.dds", data)}


def under(top, path):
    """A path as the archives name it."""
    p = key(path)
    at = p.find(top + "\\")
    return p[at:] if at >= 0 else top + "\\" + p


def extract(archives, out, name, max_size=512):
    if name not in archives:
        return None
    path = os.path.join(out, *name.split("\\"))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = archives.read(name, max_size)
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data")
    ap.add_argument("library")
    ap.add_argument("--blender", required=True)
    ap.add_argument("--addons", required=True)
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--size", type=int, default=512)
    a = ap.parse_args()
    started = time.time()
    esm = Esm(os.path.join(a.data, "Fallout4.esm"))
    every = bases(esm)
    chosen = pick(every, a.also)
    archives = Archives(a.data)
    raw = os.path.join(a.library, "data")
    models = os.path.join(a.library, "models")
    os.makedirs(models, exist_ok=True)

    jobs, items, missing = [], [], []
    for tab, form, base in chosen:
        mesh = under("meshes", base["model"])
        nif = extract(archives, raw, mesh)
        if nif is None:
            missing.append(base["edid"])
            continue
        for material in materials_of(nif):
            found = extract(archives, raw, under("materials", material))
            for texture in textures_of(found or b""):
                extract(archives, raw, under("textures", texture), a.size)
        for texture in textures_of(nif):
            extract(archives, raw, under("textures", texture), a.size)
        out = os.path.join(models, base["edid"] + ".glb")
        items.append({"edid": base["edid"], "form": "%08X" % form, "tab": tab, "type": base["type"],
                      "bounds": base["bounds"], "model": "models/%s.glb" % base["edid"]})
        if not os.path.exists(out):
            jobs.append([os.path.join(raw, *mesh.split("\\")), out])
    for name, form in enemies(esm).items():
        items.append({"edid": name, "form": "%08X" % form, "tab": "enemies", "type": "NPC_",
                      "bounds": [-20, -14, 0, 20, 14, 128], "model": ""})
    extracted = time.time()

    if jobs:
        listed = os.path.join(a.library, "jobs.json")
        with open(listed, "w") as f:
            json.dump(jobs, f)
        env = dict(os.environ, BLENDER_USER_SCRIPTS=os.path.abspath(a.addons),
                   BLENDER_USER_CONFIG=os.path.join(os.path.abspath(a.library), "blender-config"))
        subprocess.run([a.blender, "--background", "--factory-startup", "--python",
                        os.path.join(HERE, "nif_to_glb.py"), "--", listed], env=env, check=True,
                       stdout=open(os.path.join(a.library, "convert.log"), "w"), stderr=subprocess.STDOUT)
    items = [i for i in items if not i["model"] or os.path.exists(os.path.join(a.library, i["model"]))]
    with open(os.path.join(a.library, "library.json"), "w") as f:
        json.dump({"units_per_metre": 70, "items": items}, f, indent=1)
    print(len(items), "entries,", len(jobs), "converted,", len(missing), "without a mesh;",
          "read %.0f s, convert %.0f s" % (extracted - started, time.time() - extracted))


if __name__ == "__main__":
    main()
