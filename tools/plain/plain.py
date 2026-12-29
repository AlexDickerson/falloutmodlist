"""Write the site folder of a small plain: ground paint that grows grass, and scattered plants.

    python -I plain.py <Fallout4.esm> <Fallout4 - Materials.ba2>
        <Fallout4 - Meshes.ba2> <site folder> --textures <Data folder> [--seed 1] [--hills 200] [--bare-only]

Then build it with tools/sites/plugin.py. Nothing is placed by hand: the rules below and the seed decide
everything. Grass is not placed at all. The game grows it from the ground texture.
"""
import argparse
import glob
import json
import math
import os
import random
import struct
import sys
import zlib

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sites"))
import numpy as np  # noqa: E402
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from esm import CELL, STEP, Esm, bases, fields, text  # noqa: E402
from shortgrass import repoint, shrink, texture  # noqa: E402

NEAR = 5            # cells each side of the middle one that have real ground
FAR = 32            # cells each side of the middle that the distant terrain covers
PLANTED = 3         # cells each side of the middle one that get plants

DISTANT = [77, 65, 45]  # color of the ground past the loaded cells, matched in game
BASE = "LBlastedForestDirt01"           # bare soil, shows wherever no patch covers it
# (ground texture, patch size in units, share of the area it covers, which noise). Later ones lie on top.
# Mid and tall grass share one noise, so tall grass always stands inside a ring of mid grass.
PATCHES = [
    ("IronManShortGrass", 1600, .35, 0),
    ("IronManMidGrass", 1100, .42, 1),
    ("IronManTallGrass", 1100, .10, 1),
    ("LRubbleRock01Grass", 700, .08, 2),    # stony
]
# Ground textures of our own: like a game texture, growing copies of its grass at these sizes.
GRASS = {name: {"like": "LDriedGrass01", "grass": [("DriedGrassLongObj01", size), ("DriedGrassLongObj02", size * .85)]}
         for name, size in (("IronManShortGrass", .65), ("IronManMidGrass", .9), ("IronManTallGrass", 1.2))}
# The copies keep the game's dry color: their own material and their own copy of the color texture.
GRASS_MATERIAL = "Landscape\\Grass\\DriedGrassObj02.BGSM"
GRASS_COLOR = "textures\\landscape\\grass\\driedgrassobj02_d.dds"
# Mod lists repaint the ground under that grass too (yellow-green), so our ground textures have copies of its files.
GROUND = {key: "textures\\landscape\\ground\\driedgrass01_%s.dds" % key for key in "dns"}
# Mod lists repaint these two green (Enhanced Vanilla Plants). Our plants use copies of the game's own materials.
BROWN = ["Landscape\\Plants\\Bramble.BGSM", "Landscape\\Plants\\DeadShrub.BGSM"]
# name, models, per cell, closest to another plant (units), scale range, plants per clump, clump radius (units)
PLANTS = [
    ("shrubs", ["DeadShrub01", "DeadShrub02", "DeadShrub03", "DeadShrub05"], 5, 220, (.45, 1.1), 4, 550),
    ("brambles", ["Bramble01", "Bramble02", "Bramble03"], 8, 130, (.5, 1.2), 6, 400),
    ("saplings", ["TreeSapling01", "TreeSapling02", "TreeSapling03", "TreeSapling04"], 3, 160, (.5, 1.3), 5, 500),
    ("tufts", ["DriedGrassCluster01", "DriedGrassCluster03", "DriedGrassCluster04", "DriedGrassCluster05",
               "DriedGrassCluster06"], 45, 50, (.6, 1.4), 9, 500),
    ("stones", ["RockS01", "RockBoulder01", "RockBoulder02"], 4, 90, (.2, .8), 5, 260),
]
# The same columns. These are left out with --bare-only, and reach every near cell so the horizon has them.
TALL = [
    ("dead trees", ["TreeBlasted01", "TreeBlasted02", "TreeBlasted03", "TreeBlasted05", "TreeBlastedM02",
                    "TreeBlastedM03", "TreeBlastedM04"], 1.5, 300, (.6, 1.1), 5, 900),
    ("stumps and logs", ["TreeBlastedForestBurntStump02", "TreeBlastedForestBurntStump03",
                         "TreeBlastedForestBurntFallen01", "TreeBlastedForestBurntFallen03"], .5, 500, (.6, 1.0), 2, 700),
    ("rubble", ["DebrisPileSmallWood01", "DebrisPileSmallWood03", "DebrisPileSmallBrick01",
                "DebrisPileSmallConc02", "DebrisPile02"], 1, 250, (.6, 1.0), 4, 450),
]
STRAYS = .25        # share of each kind that stands alone, away from any clump


def noise(x, y, size, seed):
    """Smooth value noise, 0 to 1, with features about `size` units across; three octaves."""
    total, weight = 0.0, 0.0
    for octave, amp in enumerate((1.0, .5, .25)):
        table = np.random.default_rng([seed, octave]).random((256, 256))
        gx, gy = x / size * 2 ** octave, y / size * 2 ** octave
        i, j = np.floor(gx).astype(int), np.floor(gy).astype(int)
        fx, fy = gx - i, gy - j
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        at = lambda a, b: table[b % 256, a % 256]
        total = total + amp * ((at(i, j) * (1 - fx) + at(i + 1, j) * fx) * (1 - fy)
                               + (at(i, j + 1) * (1 - fx) + at(i + 1, j + 1) * fx) * fy)
        weight += amp
    return total / weight


def scatter(seed, forms, rules=PLANTS, reach=PLANTED, start=0):
    """Refs of the given rules inside `reach` cells of the middle.

    Each kind grows in clumps: clump middles are drawn first, more of them where a broad noise is high, then
    plants spread around each middle, the bigger ones nearer to it.
    """
    rng = random.Random(seed)
    low, high = -reach * CELL, (reach + 1) * CELL
    cells = (2 * reach + 1) ** 2
    grid, refs = {}, []             # grid: 512 unit buckets of (x, y, spacing)
    for number, (_, models, per_cell, spacing, scale, members, radius) in enumerate(rules, start):
        wanted = round(per_cell * cells)

        def middle():
            while True:
                x, y = rng.uniform(low, high), rng.uniform(low, high)
                thick = min(1.0, max(0.0, (float(noise(x, y, 6000, seed + 100 + number)) - .4) / .2))
                if rng.random() < .1 + .9 * thick:
                    return x, y

        middles = [middle() for _ in range(max(1, round(wanted * (1 - STRAYS) / members)))]
        placed, tries = 0, 0
        while placed < wanted and tries < wanted * 40:
            tries += 1
            if rng.random() < STRAYS:
                x, y, closeness = rng.uniform(low, high), rng.uniform(low, high), 0.0
            else:
                cx, cy = rng.choice(middles)
                dx, dy = rng.gauss(0, radius / 2), rng.gauss(0, radius / 2)
                x, y, closeness = cx + dx, cy + dy, max(0.0, 1 - math.hypot(dx, dy) / radius)
            if not (low <= x < high and low <= y < high):
                continue
            bx, by = int(x // 512), int(y // 512)
            if any(math.hypot(x - px, y - py) < min(spacing, s)
                   for i in range(bx - 1, bx + 2) for j in range(by - 1, by + 2) for px, py, s in grid.get((i, j), [])):
                continue
            grid.setdefault((bx, by), []).append((x, y, spacing))
            size = scale[0] + (scale[1] - scale[0]) * (.7 * closeness + .3 * rng.random())
            refs.append({"id": "g:%d.%d" % (number, placed), "base": forms[rng.choice(models)],
                         "pos": [round(x, 1), round(y, 1), 0.0], "rot": [0.0, 0.0, round(rng.uniform(0, 2 * math.pi), 3)],
                         "scale": round(size, 2), "source": "generated"})
            placed += 1
    return refs


def vanilla(archive, names, top="materials"):
    """{name: bytes} of files under `top` in one of the game's general archives."""
    with open(archive, "rb") as f:
        _, _, _, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
        entries = [struct.unpack("<I4sIIQIII", f.read(36)) for _ in range(count)]
        f.seek(names_at)
        found, wanted = {}, {(top + "\\" + n).lower(): n for n in names}
        for entry in entries:
            name = f.read(struct.unpack("<H", f.read(2))[0]).decode("cp1252").lower().replace("/", "\\")
            if name in wanted:
                here, (_, _, _, _, at, packed, size, _) = f.tell(), entry
                f.seek(at)
                data = f.read(packed or size)
                found[wanted[name]] = zlib.decompress(data) if packed else data
                f.seek(here)
    missing = set(names) - set(found)
    if missing:
        raise SystemExit("not in %s: %s" % (archive, ", ".join(sorted(missing))))
    return found


def grass_models(esm):
    """EditorID -> model path of every grass record."""
    out = {}
    for sig, a, z in esm.top_groups():
        if sig == b"GRAS":
            for _, _, flags, at, size, _ in esm.records(a, z):
                d = dict(fields(esm.data(flags, at, size)))
                out[text(d[b"EDID"])] = text(d[b"MODL"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("materials")
    ap.add_argument("meshes")
    ap.add_argument("site")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--hills", type=float, default=200, help="how far the ground rises and falls, in units")
    ap.add_argument("--textures", required=True, help="the game's Data folder, for its texture archives")
    ap.add_argument("--bare-only", action="store_true", help="flat ground, grass and low plants only")
    a = ap.parse_args()
    os.makedirs(a.site, exist_ok=True)
    save = lambda name, value: json.dump(value, open(os.path.join(a.site, name), "w"), indent=1)

    hills = 0 if a.bare_only else a.hills
    rise = lambda x, y: (noise(x, y, 9000, a.seed + 50) - .5) * 2 * hills

    side, far = (2 * NEAR + 1) * 32 + 1, 2 * FAR * 8 + 1
    origin, far_origin = [-NEAR * CELL, -NEAR * CELL], [-FAR * CELL, -FAR * CELL]
    heights = {}
    for name, start, step, size in (("near", origin, STEP, side), ("far", far_origin, 512, far)):
        xs, ys = np.meshgrid(start[0] + step * np.arange(size), start[1] + step * np.arange(size))
        heights[name] = np.round(rise(xs, ys)).astype("<i2")
        heights[name].tofile(os.path.join(a.site, "terrain_%s.bin" % name))
    save("terrain.json", {"near": {"origin": origin, "step": STEP, "cols": side, "rows": side},
                          "far": {"origin": far_origin, "step": 512, "cols": far, "rows": far}})

    def ground(x, y):
        """Height of the near terrain mesh at a point."""
        gx, gy = (x - origin[0]) / STEP, (y - origin[1]) / STEP
        i, j = min(int(gx), side - 2), min(int(gy), side - 2)
        fx, fy, h = gx - i, gy - j, heights["near"]
        return float((h[j, i] * (1 - fx) + h[j, i + 1] * fx) * (1 - fy)
                     + (h[j + 1, i] * (1 - fx) + h[j + 1, i + 1] * fx) * fy)

    esm = Esm(a.esm)
    models = grass_models(esm)
    wanted = sorted({models[name] for t in GRASS.values() for name, _ in t["grass"]})
    found = vanilla(a.meshes, wanted, "meshes")
    def put(data, *path):
        out = os.path.join(a.site, "files", *path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)

    material = vanilla(a.materials, [GRASS_MATERIAL])[GRASS_MATERIAL]
    color = GRASS_COLOR.split("\\", 1)[1].replace("\\", "/")          # as the material spells it
    put(repoint(material, color, "IronManPlain/grass_d.dds"), "Materials", "IronManPlain", "Grass.BGSM")
    archives = sorted(glob.glob(os.path.join(glob.escape(a.textures), "*Textures*.ba2")))
    put(texture(archives, GRASS_COLOR), "Textures", "IronManPlain", "grass_d.dds")
    for key, path in GROUND.items():
        put(texture(archives, path), "Textures", "IronManPlain", "ground_%s.dds" % key)
    ground_files = {key: "IronManPlain\\ground_%s.dds" % key for key in GROUND}
    textures = {}
    for ground_name, spec in GRASS.items():
        grasses = []
        for name, factor in spec["grass"]:
            # The game grows no grass from a model outside Landscape\Grass.
            path = "Landscape\\Grass\\IronManPlain_%s_%d.nif" % (name, round(factor * 100))
            put(shrink(found[models[name]], factor,
                       ("Materials\\" + GRASS_MATERIAL, "Materials\\IronManPlain\\Grass.BGSM")),
                "Meshes", *path.split("\\"))
            grasses.append({"like": name, "model": path, "factor": factor})
        textures[ground_name] = {"like": spec["like"], "files": ground_files, "grass": grasses}

    every = bases(esm)
    by_name = {v["edid"]: "%08X" % form for form, v in every.items()}
    rules = PLANTS if a.bare_only else PLANTS + TALL
    used = {by_name[m] for rule in rules for m in rule[1]}
    refs = scatter(a.seed, by_name)
    if not a.bare_only:
        refs += scatter(a.seed, by_name, TALL, NEAR, len(PLANTS))
    brown = {by_name[m] for rule in PLANTS[:2] for m in rule[1]}
    for r in refs:
        r["pos"][2] = round(ground(*r["pos"][:2]) - 4, 1)      # a little sunk, so slopes leave no gap
        if r["base"] in brown:
            r["swap"] = "IronManPlainBrown"

    copies = [[old, "IronManPlain\\" + old.split("\\")[-1]] for old in BROWN]
    for old, data in vanilla(a.materials, BROWN).items():
        path = os.path.join(a.site, "files", "Materials", "IronManPlain", old.split("\\")[-1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    save("objects.json", {"bases": {k: every[int(k, 16)] for k in sorted(used)},
                          "swaps": {"IronManPlainBrown": copies}, "refs": refs})

    xs, ys = np.meshgrid(origin[0] + STEP * np.arange(side), origin[1] + STEP * np.arange(side))
    alpha = []
    for _, size, share, which in PATCHES:
        # A fine grain on top of the patch noise ragged the edges; the wide ramp fades them.
        field = noise(xs, ys, size, a.seed + which) + .25 * (noise(xs, ys, 420, a.seed + 30 + which) - .5)
        edge = np.quantile(field, 1 - share)
        alpha.append((np.clip((field - edge) / .12 + .5, 0, 1) * 255).astype(np.uint8))
    np.stack(alpha).tofile(os.path.join(a.site, "paint_near.bin"))
    save("paint.json", {"base": BASE, "layers": [p[0] for p in PATCHES], "textures": textures})

    # Start where short grass grows, as close to the middle of the middle cell as there is such a spot.
    def open_grass(p):
        i, j = int((p[0] - origin[0]) // STEP), int((p[1] - origin[1]) // STEP)
        area = lambda layer: alpha[layer][j - 3:j + 4, i - 3:i + 4].mean() / 255
        return area(0) > .7 and area(2) < .1 and all(math.dist(p, r["pos"][:2]) > 200 for r in refs)

    centre = (CELL // 2, CELL // 2)
    spots = [(centre[0] + dx, centre[1] + dy) for dx in range(-1920, 1921, 128) for dy in range(-1920, 1921, 128)]
    start = next((p for p in sorted(spots, key=lambda p: math.dist(p, centre)) if open_grass(p)), centre)
    middle = list(centre)
    save("site.json", {"id": "Plain", "name": "Test Plain", "worldspace": "IronManPlain", "blank": True,
                       "offset": [0, 0, 0], "center": middle, "radius": NEAR * CELL, "boundary": [],
                       "water": None, "doors": [], "arrival": {"pos": list(start), "heading": 0.0},
                       "distant_color": DISTANT})
    print(len(refs), "objects")


if __name__ == "__main__":
    main()
