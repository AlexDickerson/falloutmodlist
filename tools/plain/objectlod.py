"""Object LOD for the plain: ruins and dead trees stay visible past the loaded cells.

    python -I objectlod.py <game Data folder> <site folder> <built mod folder> <LODGenx64.exe> [--work <folder>]

Writes the list LODGen reads (what xEdit's "Generate LOD" would export), runs LODGen, and leaves
Meshes\\Terrain\\<world>\\Objects\\*.BTO in the mod folder. Run it after plugin.py, again after every change of
objects. LODGen.exe comes with xEdit ("Edit Scripts"). No texture atlas: the meshes keep their own materials.

A piece with a LOD model of the game's own (MNAM) uses it. A big piece without one (house kit floors and roofs,
most bare trees) is drawn with its full model up to level 8. Small things are left out.
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sites"))
import lod  # noqa: E402
from esm import Esm, fields, text  # noqa: E402
from shortgrass import block_types  # noqa: E402

SIZE = 200          # units: longest side under which a piece without a LOD model is not drawn far off
TREE_SIZE = 350     # the same for trees, stumps and logs: saplings are thin lines from far off
ARCHIVES = ("Fallout4 - Meshes.ba2", "Fallout4 - MeshesExtra.ba2", "Fallout4 - Materials.ba2")


def lod_models(esm, wanted):
    """form -> (record flags, the MNAM model of each LOD level) of the wanted bases."""
    out = {}
    for sig, a, z in esm.top_groups():
        if sig not in (b"STAT", b"SCOL", b"MSTT", b"TREE", b"FURN", b"DOOR"):
            continue
        for _, form, flags, at, size, _ in esm.records(a, z):
            if form not in wanted:
                continue
            mnam = dict(fields(esm.data(flags, at, size))).get(b"MNAM", b"")
            out[form] = flags, [text(mnam[i * 260:(i + 1) * 260].split(b"\0")[0]) for i in range(len(mnam) // 260)]
    return out


def mesh(path):
    path = path.lower()
    return path if not path or path.startswith("meshes\\") else "meshes\\" + path


def wrap_textures(path):
    """Sets every shader to repeat its textures (they are not in an atlas). LODGen carries over values from some
    materials, such as 0xFF03, that crash the game when it draws the mesh."""
    head, blocks, strings, footer = lod.parse(path)
    blocks = list(blocks)
    for n, (block, kind) in enumerate(zip(blocks, block_types(head, len(blocks)))):
        if kind != b"BSLightingShaderProperty":
            continue
        data = bytearray(block)
        # name, extra data list, controller, two words of flags, UV offset and scale, texture set, emissive, material
        at = 8 + 4 * struct.unpack_from("<I", data, 4)[0] + 4 + 8 + 16 + 4 + 16 + 4
        struct.pack_into("<I", data, at, 3)
        blocks[n] = bytes(data)
    with open(path, "wb") as f:
        sizes = struct.pack("<%dI" % len(blocks), *map(len, blocks))
        f.write(head + sizes + strings + b"".join(blocks) + footer)


def lines(esm, site, objects, plan):
    """One line of LODGen's list for each piece to draw far off."""
    refs = [r for r in objects["refs"] if r["id"] not in set(plan.get("remove", []))] + plan.get("refs", [])
    bases = dict(objects["bases"], **plan.get("bases", {}))      # hand-placed things bring their own
    refs = [r for r in refs if not bases[r["base"]].get("new")]      # our bent roads have no distant models
    found = lod_models(esm, {int(r["base"], 16) for r in refs})
    near = site["radius"]       # plugin.py only writes what stands in the near cells (or is big and persistent)
    cx, cy = site["center"]
    out, counts = [], {"own LOD model": 0, "full model": 0, "left out": 0}
    for n, r in enumerate(refs):
        base = bases[r["base"]]
        if int(r["base"], 16) >> 24:
            counts["left out"] += 1     # a DLC piece: LODGen is only given the base game's archives
            continue
        x, y, z = r["pos"]
        flags, lod = found.get(int(r["base"], 16), (0, []))
        b = base["bounds"]
        size = max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) * r["scale"]
        full = mesh(base["model"])
        levels = [mesh(m) for m in lod[:3]] + [""] * (3 - len(lod[:3]))
        if math.hypot(x - cx, y - cy) > near + 2500 and size <= 450:
            continue
        if any(levels):
            counts["own LOD model"] += 1
        elif full and size >= (TREE_SIZE if "\\trees\\" in full else SIZE) and base["type"] in ("STAT", "SCOL", "MSTT"):
            levels = [full, full, ""]
            counts["full model"] += 1
        else:
            counts["left out"] += 1
            continue
        out.append("\t".join([
            "%08X" % (0x01000800 + n), "%08X" % 0, "%.3f" % x, "%.3f" % y, "%.3f" % z,
            *("%.4f" % math.degrees(a) for a in r["rot"]), "%.4f" % r["scale"],
            base["edid"], "%08X" % flags, "", full, *levels]))
    return out, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data")
    ap.add_argument("site")
    ap.add_argument("mod")
    ap.add_argument("lodgen")
    ap.add_argument("--work", help="where the list and LODGen's log go; a temporary folder if not given")
    a = ap.parse_args()
    load = lambda name: json.load(open(os.path.join(a.site, name)))
    site, objects = load("site.json"), load("objects.json")
    plan = load("plan.json") if os.path.exists(os.path.join(a.site, "plan.json")) else {}
    data = Path(a.data).resolve()
    mod = Path(a.mod).resolve()
    world = site["worldspace"]
    sw = struct.unpack_from("<hh", (mod / "LODSettings" / (world + ".LOD")).read_bytes())
    out, counts = lines(Esm(str(data / "Fallout4.esm")), site, objects, plan)
    work = Path(a.work or tempfile.mkdtemp(prefix="lodgen-")).resolve()
    (work / "data").mkdir(parents=True, exist_ok=True)      # no loose files: everything comes from the archives
    target = mod / "Meshes" / "Terrain" / world / "Objects"
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.[Bb][Tt][Oo]"):
        old.unlink()
    head = ["GameMode=FO4", "Worldspace=" + world, "CellSW=%d %d" % sw, "PathData=%s\\" % (work / "data"),
            "PathOutput=%s" % target]
    head += ["Resource=%s" % (data / name) for name in ARCHIVES]
    listing = work / "LODGen.txt"
    listing.write_text("\n".join(head + out) + "\n", encoding="cp1252")
    done = subprocess.run([a.lodgen, str(listing), "--dontFixTangents", "--removeUnseenFaces"], cwd=work,
                          capture_output=True, text=True, timeout=1800)
    (work / "LODGen_run.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    made = sorted(target.glob("*.[Bb][Tt][Oo]"))
    for f in made:
        wrap_textures(str(f))
    print(counts, "-", len(made), "BTO files,", sum(f.stat().st_size for f in made), "bytes; log in", work)
    if done.returncode or not made:
        print((done.stdout + done.stderr)[-3000:])
        raise SystemExit("LODGen failed, exit code %d" % done.returncode)


if __name__ == "__main__":
    main()
