"""Write the site folder of a small flat plain: ground paint that grows grass, and scattered low plants.

    python -I plain.py <Fallout4.esm> <site folder> [--seed 1]

Then build it with tools/sites/plugin.py. Nothing is placed by hand: the rules below and the seed decide
everything. Grass is not placed at all. The game grows it from the ground texture.
"""
import argparse
import json
import math
import os
import random
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sites"))
import numpy as np  # noqa: E402

from esm import CELL, STEP, Esm, bases  # noqa: E402

NEAR = 5            # cells each side of the middle one that have real ground
FAR = 32            # cells each side of the middle that the distant terrain covers
PLANTED = 3         # cells each side of the middle one that get plants

DISTANT = [64, 57, 52]  # color of the ground past the loaded cells
BASE = "LDriedGrass03"
# (ground texture, patch size in units, share of the area it covers). Later ones lie on top.
PATCHES = [
    ("LDriedGrass01", 2200, .35),           # long dried grass
    ("LDriedGrass02Weeds", 1400, .25),      # weeds
    ("LBlastedForestDirt01", 900, .15),     # bare soil
]
# name, models, per cell, closest to another plant (units), scale range, plants per clump, clump radius (units)
PLANTS = [
    ("shrubs", ["DeadShrub01", "DeadShrub02", "DeadShrub03", "DeadShrub05"], 5, 220, (.45, 1.1), 4, 550),
    ("brambles", ["Bramble01", "Bramble02", "Bramble03"], 8, 130, (.5, 1.2), 6, 400),
    ("saplings", ["TreeSapling01", "TreeSapling02", "TreeSapling03", "TreeSapling04"], 3, 160, (.5, 1.3), 5, 500),
    ("tufts", ["DriedGrassCluster01", "DriedGrassCluster03", "DriedGrassCluster04", "DriedGrassCluster05",
               "DriedGrassCluster06"], 45, 50, (.6, 1.4), 9, 500),
    ("stones", ["RockS01", "RockBoulder01", "RockBoulder02"], 4, 90, (.2, .8), 5, 260),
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


def scatter(seed, forms):
    """Refs of all plant rules inside the planted cells.

    Each kind grows in clumps: clump middles are drawn first, more of them where a broad noise is high, then
    plants spread around each middle, the bigger ones nearer to it.
    """
    rng = random.Random(seed)
    low, high = -PLANTED * CELL, (PLANTED + 1) * CELL
    cells = (2 * PLANTED + 1) ** 2
    grid, refs = {}, []             # grid: 512 unit buckets of (x, y, spacing)
    for number, (_, models, per_cell, spacing, scale, members, radius) in enumerate(PLANTS):
        wanted = per_cell * cells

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
            refs.append({"id": "g:%d" % len(refs), "base": forms[rng.choice(models)],
                         "pos": [round(x, 1), round(y, 1), 0.0], "rot": [0.0, 0.0, round(rng.uniform(0, 2 * math.pi), 3)],
                         "scale": round(size, 2), "source": "generated"})
            placed += 1
    return refs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("site")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(a.site, exist_ok=True)
    save = lambda name, value: json.dump(value, open(os.path.join(a.site, name), "w"), indent=1)

    every = bases(Esm(a.esm))
    by_name = {v["edid"]: "%08X" % form for form, v in every.items()}
    used = {by_name[m] for rule in PLANTS for m in rule[1]}
    refs = scatter(a.seed, by_name)
    save("objects.json", {"bases": {k: every[int(k, 16)] for k in sorted(used)}, "refs": refs})

    side, far = (2 * NEAR + 1) * 32 + 1, 2 * FAR * 8 + 1
    origin = [-NEAR * CELL, -NEAR * CELL]
    save("terrain.json", {"near": {"origin": origin, "step": STEP, "cols": side, "rows": side},
                          "far": {"origin": [-FAR * CELL, -FAR * CELL], "step": 512, "cols": far, "rows": far}})
    np.zeros((side, side), "<i2").tofile(os.path.join(a.site, "terrain_near.bin"))
    np.zeros((far, far), "<i2").tofile(os.path.join(a.site, "terrain_far.bin"))

    xs, ys = np.meshgrid(origin[0] + STEP * np.arange(side), origin[1] + STEP * np.arange(side))
    alpha = []
    for number, (_, size, share) in enumerate(PATCHES):
        field = noise(xs, ys, size, a.seed + number)
        edge = np.quantile(field, 1 - share)
        alpha.append((np.clip((field - edge) / .08 + .5, 0, 1) * 255).astype(np.uint8))
    np.stack(alpha).tofile(os.path.join(a.site, "paint_near.bin"))
    save("paint.json", {"base": BASE, "layers": [p[0] for p in PATCHES]})

    middle = [CELL // 2, CELL // 2]
    save("site.json", {"id": "Plain", "name": "Test Plain", "worldspace": "IronManPlain", "blank": True,
                       "offset": [0, 0, 0], "center": middle, "radius": NEAR * CELL, "boundary": [],
                       "water": None, "doors": [], "arrival": {"pos": middle, "heading": 0.0},
                       "distant_color": DISTANT})
    print(len(refs), "plants")


if __name__ == "__main__":
    main()
