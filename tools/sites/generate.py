"""Make up the country around a freshly cut site: hills, roads that carry on, and things standing on them.

    python -I generate.py <Fallout4.esm> <site folder> [--seed 1]

Inside the circle nothing moves. Run it once on what cut.py wrote (it starts from terrain_near.bin).
"""
import argparse
import json
import math
import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

from cut import category  # noqa: E402
from esm import CELL, Esm, bases  # noqa: E402

KEEP = 1000             # originals and their ground stay as they were this far past the circle
BLEND = 4000            # the ground turns from the old into the made up over this much
FAR_CELLS = 32
# Fallout4.esm: clusters of blasted trees and dead trunks, for places whose own trees give out.
DEAD_TREES = [0x13463C, 0x13463E, 0x134641]


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def noise(x, y, size, seed):
    """Value noise in -1..1 with features about `size` across."""
    table = np.random.default_rng(seed).uniform(-1, 1, (256, 256))
    gx, gy = x / size, y / size
    i, j = np.floor(gx).astype(int), np.floor(gy).astype(int)
    fx, fy = smooth(gx - i), smooth(gy - j)
    at = lambda di, dj: table[(i + di) % 256, (j + dj) % 256]
    return (at(0, 0) * (1 - fx) * (1 - fy) + at(1, 0) * fx * (1 - fy)
            + at(0, 1) * (1 - fx) * fy + at(1, 1) * fx * fy)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("site")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    path = lambda name: os.path.join(a.site, name)
    load = lambda name: json.load(open(path(name)))
    site, objects, terrain = load("site.json"), load("objects.json"), load("terrain.json")
    near = terrain["near"]
    if "far" in terrain:
        sys.exit("already generated: cut again first")
    old = np.fromfile(path("terrain_near.bin"), "<i2").reshape(near["rows"], near["cols"]).astype(float)
    cx, cy = site["center"]
    radius = site["radius"]
    rand = np.random.default_rng(a.seed)

    def at(grid, x, y):
        """Height of the old land, held at its edge value outside it."""
        gx = np.clip((np.asarray(x) - near["origin"][0]) / near["step"], 0, near["cols"] - 1.001)
        gy = np.clip((np.asarray(y) - near["origin"][1]) / near["step"], 0, near["rows"] - 1.001)
        i, j = gx.astype(int), gy.astype(int)
        fx, fy = gx - i, gy - j
        return (grid[j, i] * (1 - fx) * (1 - fy) + grid[j, i + 1] * fx * (1 - fy)
                + grid[j + 1, i] * (1 - fx) * fy + grid[j + 1, i + 1] * fx * fy)

    ring = np.linspace(0, 2 * math.pi, 180, endpoint=False)
    edge = at(old, cx + radius * np.sin(ring), cy + radius * np.cos(ring))
    around = np.concatenate([edge, edge[:1]])

    def height(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        d = np.hypot(x - cx, y - cy)
        angle = np.arctan2(x - cx, y - cy) % (2 * math.pi)
        # Carry the height of the rim outward, easing to the average, and raise broken hills on it.
        rim = np.interp(angle, np.append(ring, 2 * math.pi), around)
        base = rim + (np.median(edge) - rim) * smooth((d - radius) / 20000)
        ridge = 1 - np.abs(noise(x, y, 9000, a.seed))
        hills = 2200 * ridge ** 2 + 500 * noise(x, y, 3500, a.seed + 1) + 140 * noise(x, y, 1100, a.seed + 2) - 600
        made = base + hills * smooth((d - radius - KEEP) / 9000)
        w = smooth((d - radius - KEEP) / BLEND)
        inside = (x >= near["origin"][0]) & (y >= near["origin"][1]) \
            & (x <= near["origin"][0] + near["step"] * (near["cols"] - 1)) \
            & (y <= near["origin"][1] + near["step"] * (near["rows"] - 1))
        w = np.where(inside, w, 1.0)
        return np.clip((1 - w) * at(old, x, y) + w * made, -30000, 30000)

    def grid(origin, step, cols):
        xs, ys = origin[0] + step * np.arange(cols), origin[1] + step * np.arange(cols)
        return np.round(height(*np.meshgrid(xs, ys)))

    # Fade to the made-up land before the near grid ends, or its border would show as a seam.
    new_near = grid(near["origin"], near["step"], near["cols"])
    far = {"origin": [(math.floor(cx / CELL) - FAR_CELLS) * CELL, (math.floor(cy / CELL) - FAR_CELLS) * CELL],
           "step": 512}
    far["cols"] = far["rows"] = (2 * FAR_CELLS) * 8 + 1
    new_far = grid(far["origin"], 512, far["cols"])

    known = objects["bases"]
    dist = lambda p: math.hypot(p[0] - cx, p[1] - cy)
    refs = [r for r in objects["refs"] if dist(r["pos"]) < radius + KEEP]
    number = [0]

    def add(base, x, y, z, rot, scale=1.0):
        number[0] += 1
        refs.append({"id": "g:%d" % number[0], "base": base, "pos": [round(float(x), 1), round(float(y), 1),
                     round(float(z), 1)], "rot": [round(float(v), 4) for v in rot], "scale": round(float(scale), 3),
                     "source": "generated"})

    # Roads: repeat the outermost stretch of road, piece for piece, out along its own line.
    roads = [r for r in refs if known[r["base"]]["category"] == "road" and "sign" not in
             known[r["base"]]["model"].lower()]
    ends = []
    for r in sorted(roads, key=lambda r: -dist(r["pos"])):
        if dist(r["pos"]) > radius - 1500 and all(math.dist(r["pos"][:2], e["pos"][:2]) > 5000 for e in ends):
            ends.append(r)
    for end in ends:
        stretch = [r for r in roads if math.dist(r["pos"][:2], end["pos"][:2]) < 1600]
        back = np.mean([r["pos"][:2] for r in roads if 800 < math.dist(r["pos"][:2], end["pos"][:2]) < 3500]
                       or [[cx, cy]], axis=0)
        way = np.array(end["pos"][:2]) - back
        way /= np.linalg.norm(way)
        along = [float(np.dot(np.array(r["pos"][:2]) - end["pos"][:2], way)) for r in stretch]
        length = max(512.0, max(along) - min(along) + 256)
        for k in range(1, int(14000 / length) + 1):
            for r in stretch:
                x, y = r["pos"][0] + way[0] * length * k, r["pos"][1] + way[1] * length * k
                add(r["base"], x, y, height(x, y) + r["pos"][2] - at(old, *r["pos"][:2]), r["rot"], r["scale"])
    road_spots = np.array([r["pos"][:2] for r in refs if known[r["base"]]["category"] == "road"] or [[0, 0]])

    # Filler: more of what already grows and lies here, clumped by noise.
    esm_bases = None
    pools = {}
    for kind in ("rock", "tree", "wreck"):
        have = [r for r in refs if r["source"] == "original" and known[r["base"]]["category"] == kind]
        pools[kind] = have
    if len(pools["tree"]) < 20:
        esm_bases = bases(Esm(a.esm))
        for form in DEAD_TREES:
            known["%08X" % form] = dict(esm_bases[form], category=category(esm_bases[form]))
        pools["tree"] += [{"base": "%08X" % f, "scale": 1.0, "rot": [0, 0, 0]} for f in DEAD_TREES] * 7

    def size(r):
        b = known[r["base"]]["bounds"]
        return max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) * r["scale"]

    def scatter(pool, inner, outer, spacing, chance, smallest=0.0):
        pool = [r for r in pool if size(r) >= smallest]
        if not pool:
            return
        for gy in np.arange(cy - outer, cy + outer, spacing):
            for gx in np.arange(cx - outer, cx + outer, spacing):
                x, y = gx + rand.uniform(-.45, .45) * spacing, gy + rand.uniform(-.45, .45) * spacing
                if not inner < math.hypot(x - cx, y - cy) < outer:
                    continue
                clump = 1.6 * max(0.0, float(noise(np.float64(x), np.float64(y), 2500, a.seed + 3)) + .35)
                if rand.random() > chance * clump or np.min(np.hypot(*(road_spots - (x, y)).T)) < 700:
                    continue
                r = pool[rand.integers(len(pool))]
                # How high the thing's origin sat above the ground where it was copied from.
                lift = r["pos"][2] - float(at(old, *r["pos"][:2])) if "pos" in r else -20
                add(r["base"], x, y, float(height(x, y)) + min(max(lift, -200), 60),
                    [r["rot"][0], r["rot"][1], rand.uniform(0, 2 * math.pi)], r["scale"] * rand.uniform(.85, 1.2))

    first = radius + KEEP
    scatter(pools["rock"], first, first + 7000, 900, .5)
    scatter(pools["tree"], first, first + 7000, 650, .6)
    scatter(pools["wreck"], first, first + 5000, 2500, .25)
    scatter(pools["rock"], first + 7000, first + 22000, 2600, .5, smallest=600)
    scatter(pools["tree"], first + 7000, first + 18000, 1800, .5, smallest=500)

    terrain["far"] = far
    new_near.astype("<i2").tofile(path("terrain_near.bin"))
    new_far.astype("<i2").tofile(path("terrain_far.bin"))
    json.dump(terrain, open(path("terrain.json"), "w"), separators=(",", ":"))
    json.dump({"bases": known, "refs": refs}, open(path("objects.json"), "w"), separators=(",", ":"))
    made = sum(r["source"] == "generated" for r in refs)
    print(len(refs), "refs,", made, "generated,", len(ends), "road ends")


if __name__ == "__main__":
    main()
