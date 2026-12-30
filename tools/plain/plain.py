"""Write the site folder of a small plain: ground paint that grows grass, and scattered plants.

    python -I plain.py <Fallout4.esm> <Fallout4 - Materials.ba2>
        <Fallout4 - Meshes.ba2> <site folder> --textures <Data folder> [--seed 1] [--hills 600] [--ruins 4] [--bare-only]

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

import forest  # noqa: E402
import ruins  # noqa: E402
import suburb  # noqa: E402
from esm import CELL, STEP, Esm, bases, fields, text  # noqa: E402
from shortgrass import material_of, repoint, shrink, texture, texture_of, tint  # noqa: E402

NEAR = 5            # cells each side of the middle one that have real ground
FAR = 32            # cells each side of the middle that the distant terrain covers
PLANTED = 3         # cells each side of the middle one that get plants

# Colors of the ground past the loaded cells, to be matched in game: bare soil, and what each patch looks like
# from far off.
SOIL = [70, 56, 45]
TINT = {"IronManShortGrass": [84, 68, 53], "IronManMidGrass": [91, 74, 58], "IronManTallGrass": [93, 78, 62],
        "IronManStony": [73, 62, 53]}
RUIN_GROUND = "LBlastedForestDirt01"    # grows nothing
BASE = "IronManBareSoil"                # shows wherever no patch covers it; a GRASS entry
# (ground texture, patch size in units, share of the area it covers, which noise). Later ones lie on top.
# Mid and tall grass share one noise, so tall grass always stands inside a ring of mid grass.
PATCHES = [
    ("IronManShortGrass", 1600, .35, 0),
    ("IronManMidGrass", 1100, .42, 1),
    ("IronManTallGrass", 1100, .10, 1),
    ("IronManStony", 700, .08, 2),
]
# Ground textures of our own: like a game texture, growing copies of game grasses. Per grass: the game's grass
# record, size, and how many grow (a multiple of that record's own density).
GRASS = {
    "IronManShortGrass": [("DriedGrassLongObj01", .65, 3), ("DriedGrassLongObj02", .55, 3)],
    "IronManMidGrass": [("DriedGrassLongObj01", .95, 1.5), ("DriedGrassLongObj02", .8, 1.5)],
    # Tall grass is other meshes, upright clumps, so it does not read as more of the same.
    "IronManTallGrass": [("DriedGrassObj01", 1.6, 1), ("DriedGrassObj02", 1.5, 1.5)],
    # Thin small tufts and dead twigs, so the bare patches are not smooth and empty.
    BASE: [("DriedGrassLongObj01", .45, .8), ("BlastedForestTwigsObj01", .5, .6)],
    # Stony ground. The game's own grows RockGrass weeds, which mod lists paint yellow-green.
    "IronManStony": [("DriedGrassObj01Sparse", .8, 1), ("DriedGrassLongObj01", .45, .8)],
}
LIKE = "LDriedGrass01"                  # the ground texture ours are copies of, with copies of its files (GROUND)
# Except these, which keep the installed textures of the game texture they are like.
OWN_LOOK = {BASE: "LBlastedForestDirt01", "IronManStony": "LRubbleRock01Grass"}
# Color textures to warm up (red, green, blue factors): DriedGrassObj01 is greyer than the grass around it.
WARMER = {"driedgrassobj01_d.dds": (1.06, 1.0, .86)}
# The copies keep the game's dry color: each has its own material and its own copy of the color texture.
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
SITE = {"id": "Plain", "name": "Test Plain", "worldspace": "IronManPlain"}


def become_forest():
    """Swap the plain's rules for the forest's (forest.py)."""
    global SITE, SOIL, BASE, PLANTS, TALL, PATCHES
    old_base = BASE
    SITE, SOIL, BASE, PLANTS, TALL, PATCHES = (forest.SITE, forest.SOIL, forest.BASE, forest.PLANTS, forest.TALL,
                                               forest.PATCHES)
    del GRASS[old_base], OWN_LOOK[old_base], GRASS["IronManTallGrass"]
    GRASS[BASE], OWN_LOOK[BASE] = forest.FLOOR, forest.FLOOR_LIKE
    del GRASS["IronManShortGrass"], GRASS["IronManMidGrass"]
    add_forest_grass(GRASS, OWN_LOOK)
    TINT["IronManForestShort"], TINT["IronManForestMid"] = TINT["IronManShortGrass"], TINT["IronManMidGrass"]


def add_forest_grass(grass, own_look):
    for name, spec in forest.GRASS.items():
        grass[name], own_look[name] = spec, forest.FLOOR_LIKE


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


def scatter(seed, forms, rules=PLANTS, reach=PLANTED, start=0, box=None):
    """Refs of the given rules inside `reach` cells of the middle.

    Each kind grows in clumps: clump middles are drawn first, more of them where a broad noise is high, then
    plants spread around each middle, the bigger ones nearer to it.
    """
    rng = random.Random(seed)
    x0, y0, x1, y1 = box or (-reach * CELL, -reach * CELL, (reach + 1) * CELL, (reach + 1) * CELL)
    cells = (x1 - x0) * (y1 - y0) / CELL ** 2
    grid, refs = {}, []             # grid: 512 unit buckets of (x, y, spacing)
    for number, (_, models, per_cell, spacing, scale, members, radius) in enumerate(rules, start):
        wanted = round(per_cell * cells)

        def middle():
            while True:
                x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
                thick = min(1.0, max(0.0, (float(noise(x, y, 6000, seed + 100 + number)) - .4) / .2))
                if rng.random() < .1 + .9 * thick:
                    return x, y

        middles = [middle() for _ in range(max(1, round(wanted * (1 - STRAYS) / members)))]
        placed, tries = 0, 0
        while placed < wanted and tries < wanted * 40:
            tries += 1
            if rng.random() < STRAYS:
                x, y, closeness = rng.uniform(x0, x1), rng.uniform(y0, y1), 0.0
            else:
                cx, cy = rng.choice(middles)
                dx, dy = rng.gauss(0, radius / 2), rng.gauss(0, radius / 2)
                x, y, closeness = cx + dx, cy + dy, max(0.0, 1 - math.hypot(dx, dy) / radius)
            if not (x0 <= x < x1 and y0 <= y < y1):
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


def hill(x, y, hills, seed):
    """Height of the untouched ground: broad hills with smaller rolls on them."""
    return ((noise(x, y, 6000, seed + 50) - .5) * 2 + (noise(x, y, 2200, seed + 51) - .5) * .4) * hills


def distant(x, y, near_origin, seed):
    """Color of the ground past the loaded cells at every point: the grass patches carried on into the distance,
    so there is no repeating tile to see."""
    color = np.zeros(x.shape + (3,)) + SOIL
    # Same noise and shares as the near paint, so a patch continues across the edge of the near ground.
    for (name, size, share, which), edge in zip(PATCHES, near_origin):
        field = noise(x, y, size, seed + which) + .25 * (noise(x, y, 420, seed + 30 + which) - .5)
        cover = np.clip((field - edge) / .12 + .5, 0, 1)[..., None]
        color = color * (1 - cover) + np.array(TINT[name]) * cover
    return color + ((noise(x, y, 5000, seed + 60) - .5) * 14)[..., None]


def grass_textures(esm, a, grass_rules, own_look):
    """Write our grass meshes, materials and textures into the site folder. Returns paint.json's "textures"."""
    models = grass_models(esm)
    wanted = sorted({models[name] for grasses in grass_rules.values() for name, _, _ in grasses})
    found = vanilla(a.meshes, wanted, "meshes")
    def put(data, *path):
        out = os.path.join(a.site, "files", *path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)

    archives = sorted(glob.glob(os.path.join(glob.escape(a.textures), "*Textures*.ba2")))
    materials = {model: material_of(found[model]) for model in wanted}
    ours = {}                           # the game's material -> ours
    for old, data in vanilla(a.materials, sorted({m.split("\\", 1)[1] for m in materials.values()})).items():
        color = texture_of(data)        # as the material spells it, under textures\
        name, painted = old.split("\\")[-1], color.replace("\\", "/").split("/")[-1]
        put(repoint(data, color, "IronManPlain/" + painted), "Materials", "IronManPlain", name)
        dds = texture(archives, "textures\\" + color.replace("/", "\\"))
        if painted.lower() in WARMER:
            dds = tint(dds, WARMER[painted.lower()])
        put(dds, "Textures", "IronManPlain", painted)
        ours[old.lower()] = "Materials\\IronManPlain\\" + name
    for key, path in GROUND.items():
        put(texture(archives, path), "Textures", "IronManPlain", "ground_%s.dds" % key)
    ground_files = {key: "IronManPlain\\ground_%s.dds" % key for key in GROUND}
    textures = {}
    for ground_name, spec in grass_rules.items():
        grasses = []
        for name, factor, density in spec:
            # The game grows no grass from a model outside Landscape\Grass.
            path = "Landscape\\Grass\\IronManPlain_%s_%d.nif" % (name, round(factor * 100))
            old = materials[models[name]]
            put(shrink(found[models[name]], factor, (old, ours[old.split("\\", 1)[1].lower()])),
                "Meshes", *path.split("\\"))
            grasses.append({"like": name, "model": path, "factor": factor, "density": density})
        textures[ground_name] = ({"like": own_look[ground_name], "grass": grasses} if ground_name in own_look
                                 else {"like": LIKE, "files": ground_files, "grass": grasses})
    return textures


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("materials")
    ap.add_argument("meshes")
    ap.add_argument("site")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--hills", type=float, default=600, help="how far the ground rises and falls, in units")
    ap.add_argument("--kind", choices=("plain", "forest", "suburb"), default="plain")
    ap.add_argument("--ruins", type=int, help="how many groups of ruins to copy from the game's map")
    ap.add_argument("--map", help="a painted map folder (painted.py); --kind, --ruins and --hills are then unused")
    ap.add_argument("--textures", required=True, help="the game's Data folder, for its texture archives")
    ap.add_argument("--bare-only", action="store_true", help="flat ground, grass and low plants only")
    a = ap.parse_args()
    if a.map:
        import painted
        return painted.main(a, sys.modules[__name__])
    wooded, built = a.kind == "forest", a.kind == "suburb"
    if wooded:
        become_forest()
    if built:
        global SITE
        SITE = suburb.SITE
    if a.ruins is None:
        a.ruins = forest.RUINS if wooded else suburb.HOUSES if built else 4
    os.makedirs(a.site, exist_ok=True)
    save = lambda name, value: json.dump(value, open(os.path.join(a.site, name), "w"), indent=1)

    hills = 0 if a.bare_only else a.hills
    side, far = (2 * NEAR + 1) * 32 + 1, 2 * FAR * 8 + 1
    origin, far_origin = [-NEAR * CELL, -NEAR * CELL], [-FAR * CELL, -FAR * CELL]
    heights = {}
    for name, start, step, size in (("near", origin, STEP, side), ("far", far_origin, 512, far)):
        xs, ys = np.meshgrid(start[0] + step * np.arange(size), start[1] + step * np.arange(size))
        heights[name] = np.round(hill(xs, ys, hills, a.seed)).astype("<i2")
    esm = Esm(a.esm)
    every = bases(esm)
    centre = (CELL // 2, CELL // 2)
    spots, pads = [], []
    if built:
        suburb.flatten(heights["near"], origin, STEP)
        spots = suburb.lots(ruins.library(esm, every, suburb.FLATNESS), a.seed, a.ruins)
        pads = ruins.level(heights["near"], origin, spots)
    elif a.ruins and not a.bare_only:
        spots = ruins.choose(ruins.library(esm, every), a.seed, a.ruins, PLANTED * CELL, centre,
                             "shacks\\" if wooded else None)
        pads = ruins.level(heights["near"], origin, spots)
    # Ground sculpted by hand wins. The editor writes it, this script only reads it.
    hand = os.path.join(a.site, "terrain_hand.bin")
    if os.path.exists(hand):
        heights["near"] = np.fromfile(hand, "<i2").reshape(side, side)
        pads = [float(heights["near"][int((y - origin[1]) // STEP), int((x - origin[0]) // STEP)])
                for _, x, y, _ in spots]
    at, every4 = (origin[0] - far_origin[0]) // 512, heights["near"][::4, ::4]
    heights["far"][at:at + every4.shape[0], at:at + every4.shape[1]] = every4
    for name in heights:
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

    textures = grass_textures(esm, a, GRASS, OWN_LOOK)

    by_name = {v["edid"]: "%08X" % form for form, v in every.items()}
    rules = PLANTS if a.bare_only else PLANTS + TALL
    used = {by_name[m] for rule in rules for m in rule[1]}
    refs = scatter(a.seed, by_name, PLANTS)
    if not a.bare_only:
        refs += scatter(a.seed, by_name, TALL, NEAR, len(PLANTS))
    # Under a ruin only the small tufts stay.
    places, tracks = [], []
    if wooded and not a.bare_only:
        places = forest.clearings(a.seed, spots, centre, PLANTED * CELL)
        tracks = forest.trails(a.seed, places, centre, len(spots))
        refs = forest.thin(refs, places, tracks, PLANTS + TALL)
    tufts = "g:%d." % [r[0] for r in PLANTS].index("tufts")
    for group, x, y, turn in spots:
        refs = [r for r in refs if r["id"].startswith(tufts)
                or ruins.inside(r["pos"][0], r["pos"][1], group, x, y, turn) > 100]
    if wooded and not a.bare_only:
        low, high = -PLANTED * CELL, (PLANTED + 1) * CELL
        trees = [r for r in refs if forest.is_tree(every[int(r["base"], 16)]["edid"])
                 and low <= r["pos"][0] < high and low <= r["pos"][1] < high]
        ring = forest.rings(trees, by_name)
        xs, ys = np.array([r["pos"][0] for r in ring]), np.array([r["pos"][1] for r in ring])
        keep = forest.from_trails(xs, ys, tracks) > forest.TRAIL + 20
        for x, y, radius in places:
            keep &= np.hypot(xs - x, ys - y) > radius
        for group, x, y, turn in spots:
            keep &= ruins.inside(xs, ys, group, x, y, turn) > 100
        refs += [r for r, k in zip(ring, keep) if k]
        used |= {r["base"] for r in ring}
    if built:
        paved = suburb.street(a.seed, by_name)
        refs = [r for r in refs if suburb.road_mask(*r["pos"][:2]) == 0 and abs(r["pos"][1]) > suburb.ROAD + 200
                or abs(r["pos"][0]) > suburb.HALF + 600]
        used |= {by_name[m] for m in suburb.names()}
    brown = {by_name[m] for rule in PLANTS for m in rule[1] if m.startswith(("Bramble", "DeadShrub"))}
    for r in refs:
        r["pos"][2] = round(ground(*r["pos"][:2]) - 4 + r.pop("lift", 0), 1)     # a little sunk, so slopes leave no gap
        if r["base"] in brown:
            r["swap"] = "IronManPlainBrown"
    ruined = ruins.placed(spots, pads)
    used |= {r["base"] for r in ruined}
    refs += ruined
    if built:
        refs += paved

    swaps = {}
    if wooded:
        swaps = forest.DRY
        for r in refs:
            if every[int(r["base"], 16)]["edid"].startswith("DriedGrassCluster"):
                r["swap"] = "IronManForestDry"
    copies = [[old, "IronManPlain\\" + old.split("\\")[-1]] for old in BROWN]
    for old, data in vanilla(a.materials, BROWN).items():
        path = os.path.join(a.site, "files", "Materials", "IronManPlain", old.split("\\")[-1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    save("objects.json", {"bases": {k: every[int(k, 16)] for k in sorted(used)},
                          "swaps": {"IronManPlainBrown": copies, **swaps}, "refs": refs})

    xs, ys = np.meshgrid(origin[0] + STEP * np.arange(side), origin[1] + STEP * np.arange(side))
    alpha, edges = [], []
    for _, size, share, which in PATCHES:
        # A fine grain on top of the patch noise ragged the edges; the wide ramp fades them.
        field = noise(xs, ys, size, a.seed + which) + .25 * (noise(xs, ys, 420, a.seed + 30 + which) - .5)
        edge = np.quantile(field, 1 - share)
        edges.append(float(edge))
        alpha.append((np.clip((field - edge) / .12 + .5, 0, 1) * 255).astype(np.uint8))
    # Bare dirt under the ruins, so no grass comes up through their floors.
    under = np.zeros(xs.shape)
    for group, x, y, turn in spots:
        under = np.maximum(under, np.clip(1 - ruins.inside(xs, ys, group, x, y, turn) / 250, 0, 1))
    if tracks:
        under = np.maximum(under, np.clip((forest.TRAIL + 80 - forest.from_trails(xs, ys, tracks)) / 80, 0, 1))
    if built:
        under = np.maximum(under, suburb.road_mask(xs, ys))
    alpha = [(layer * (1 - under)).astype(np.uint8) for layer in alpha]
    layers = [p[0] for p in PATCHES]
    if under.any():
        alpha.append((under * 255).astype(np.uint8))
        layers.append(RUIN_GROUND)
    np.stack(alpha).tofile(os.path.join(a.site, "paint_near.bin"))
    xs, ys = np.meshgrid(far_origin[0] + 256 * np.arange(2 * far - 1), far_origin[1] + 256 * np.arange(2 * far - 1))
    np.clip(distant(xs, ys, edges, a.seed), 0, 255).astype(np.uint8).tofile(os.path.join(a.site, "distant.bin"))
    save("paint.json", {"base": BASE, "layers": layers, "textures": textures})

    # Start where short grass grows, as close to the middle of the middle cell as there is such a spot.
    def open_grass(p):
        i, j = int((p[0] - origin[0]) // STEP), int((p[1] - origin[1]) // STEP)
        area = lambda layer: alpha[layer][j - 3:j + 4, i - 3:i + 4].mean() / 255
        return area(0) > .7 and area(2) < .1 and all(math.dist(p, r["pos"][:2]) > 200 for r in refs)

    near_middle = [(centre[0] + dx, centre[1] + dy) for dx in range(-1920, 1921, 128) for dy in range(-1920, 1921, 128)]
    # In the forest the trails set out from the middle, so that is where you arrive.
    start = centre if wooded else next(
        (p for p in sorted(near_middle, key=lambda p: math.dist(p, centre)) if open_grass(p)), centre)
    middle = list(centre)
    # Face the first ruin.
    heading = math.atan2(spots[0][1] - start[0], spots[0][2] - start[1]) if spots else 0.0
    if built:
        start, heading = suburb.ARRIVAL, suburb.HEADING
    save("site.json", {**SITE, "blank": True,
                       "offset": [0, 0, 0], "center": middle, "radius": NEAR * CELL, "boundary": [],
                       "water": None, "doors": [], "arrival": {"pos": list(start), "heading": round(heading, 3)},
                       "distant_color": SOIL, "distant_step": 256})
    print(len(refs), "objects")


if __name__ == "__main__":
    main()
