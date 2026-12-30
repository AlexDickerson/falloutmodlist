"""The forest: the plain's generator with trees, undergrowth, leaf litter, and trails between clearings.

An encounter needs ground to move through, so the wood is not even: trails run from the arrival point to a few
clearings (the ruins stand in some of them), and trees keep off both.
"""
import math
import random
import zlib

import numpy as np

SITE = {"id": "Forest", "name": "Test Forest", "worldspace": "IronManForest"}
RUINS = 3
CLEARINGS = 3           # besides the ruins' own
CLEAR = 900             # radius of a clearing
TRAIL = 110             # half width of the bare track

# name, models, per cell, closest to another (units), scale range, per clump, clump radius (units)
PLANTS = [
    ("undergrowth", ["TreeElmUndergrowth01Static", "TreeElmUndergrowth02Static"], 17, 150, (.6, 1.2), 6, 500),
    # the shrub groups hold holly and hedge leaves, which are green
    ("shrubs", ["DeadShrub01", "DeadShrub02", "DeadShrub03", "DeadShrub05", "DeadShrub06"],
     18, 150, (.5, 1.1), 5, 450),
    ("brambles", ["Bramble01", "Bramble02", "Bramble03"], 12, 130, (.5, 1.2), 6, 400),
    ("litter", ["BranchPileBark01", "BranchPile01", "TreefallenBranch01", "TreefallenBranch02", "LeafPile01",
                "LeafPile02"], 11, 115, (.6, 1.2), 4, 350),
    ("tufts", ["DriedGrassCluster01", "DriedGrassCluster03", "DriedGrassCluster04", "DriedGrassCluster05",
               "DriedGrassCluster06"], 12, 50, (.6, 1.3), 7, 400),
    ("stones", ["RockS01", "RockBoulder01", "RockBoulder02"], 3, 90, (.3, 1.0), 4, 260),
]
TALL = [
    ("saplings", ["TreeSapling01", "TreeSapling02", "TreeSapling03", "TreeSapling04"], 12, 150, (.7, 1.4), 5, 450),
    ("trees", ["TreeMapleForest1", "TreeMapleForest2", "TreeMapleForest3", "TreeMapleForest4", "TreeMapleForest5",
               "TreeMapleForest6", "TreeElmForest01Static", "TreeElmForest02Static"], 30, 215, (.7, 1.1), 9, 1100),
    ("stumps and logs", ["TreeStump01", "TreeStump02", "TreeLog01", "TreeBlastedForestBurntFallen01"],
     2, 300, (.7, 1.1), 3, 600),
]

SOIL = [68, 52, 38]
BASE = "IronManForestFloor"
# Grass everywhere, the same as the tufts at the trunks (same leaf sheet, same color), so those read as thicker spots
# and not as islands. The patches only differ in height.
PATCHES = [
    ("IronManForestShort", 1400, .45, 0),
    ("IronManForestMid", 900, .3, 1),
    ("IronManStony", 700, .05, 2),
]
GRASS = {"IronManForestShort": [("DriedGrassObj03", .8, 6), ("DriedGrassObj03", .5, 6)],
         "IronManForestMid": [("DriedGrassObj03", 1.1, 5), ("DriedGrassObj03", .7, 5)]}
# Each grass is placed on its own, so the same one twice at two sizes fills the gaps one leaves, and a
# wispy one between them hides the rows the game plants in.
FLOOR = [("DriedGrassObj03", .6, 7), ("DriedGrassObj03", .4, 7), ("DriedGrassLongObj01", .75, 4),
         ("BlastedForestTwigsObj01", .7, .7)]
# The tufts' own material is repainted by mod lists. They take our copy of it, which the floor grass brings along.
SHEET = "Landscape\\Grass\\GrassSheet01.BGSM"
DRY = {"IronManForestDry": [[SHEET, "IronManPlain\\GrassSheet01.BGSM"]]}
FLOOR_LIKE = "LFallenLeaves01"


# Around the foot of every tree, so no trunk just stops in the dirt: a root piece under it and a few small things.
ROOTS, BIG_ROOT = ["TreeRoots02", "TreeRoots03", "TreeRoots04", "TreeRoots05"], "TreeRoots01"
# models, share, scale range
AT_FOOT = [
    (["DriedGrassCluster01", "DriedGrassCluster03", "DriedGrassCluster04", "DriedGrassCluster05",
      "DriedGrassCluster06"], 45, (.7, 1.3)),
    (["LeafPile01"], 8, (.35, .65)),
    (["LeafPile02", "LeafPile03"], 17, (.6, 1.1)),
    (["RockS01"], 14, (.35, .9)),
    (["TreeSapling01", "TreeSapling02", "TreeSapling03", "TreeSapling04"], 8, (.45, .9)),
    (["DeadShrub01", "DeadShrub03"], 7, (.3, .55)),
]
# How far each tree's trunk reaches from its middle at ground level, measured on the meshes. Tufts hug that line.
TRUNK = {"TreeMapleForest1": 45, "TreeMapleForest2": 41, "TreeMapleForest3": 34, "TreeMapleForest4": 28,
         "TreeMapleForest5": 20, "TreeMapleForest6": 15, "TreeElmForest01Static": 85, "TreeElmForest02Static": 58}
HUG = ["DriedGrassCluster01", "DriedGrassCluster03"]     # the full clumps; the others are flat cards


def is_tree(name):
    return name.startswith(("TreeMapleForest", "TreeElmForest"))


def rings(trees, forms):
    """The refs around the given tree refs. Each tree draws from its own stream, so repainting moves nothing else.
    "lift" is how far above the usual, slightly sunk height a ref belongs."""
    out = []
    names = {form: name for name, form in forms.items()}
    for tree in trees:
        x, y = tree["pos"][:2]
        rng = random.Random(zlib.crc32(("ring %d %d" % (round(x), round(y))).encode()))
        size = tree["scale"]

        def put(n, name, px, py, scale, lift=0):
            out.append({"id": "%s:b%s" % (tree["id"], n), "base": forms[name],
                        "pos": [round(px, 1), round(py, 1), 0.0],
                        "rot": [0.0, 0.0, round(rng.uniform(0, 2 * math.pi), 3)], "scale": round(scale, 2),
                        "source": "generated", "lift": lift})

        trunk = TRUNK.get(names[tree["base"]], 30) * size
        turn = rng.uniform(0, 2 * math.pi)
        # One root, and a second on the other side of a thick trunk.
        for n in range(2 if trunk > 25 else 1):
            put("r%d" % n, BIG_ROOT if rng.random() < .05 else rng.choice(ROOTS), x, y, size * rng.uniform(.85, 1.15), 4)
            out[-1]["rot"][2] = round((turn + n * rng.uniform(2.2, 4.1)) % (2 * math.pi), 3)
        # Tufts against the bark, uneven around it, so the line where it meets the dirt is broken.
        angle = rng.uniform(0, 2 * math.pi)
        hugging = 3 + (trunk > 35) + (trunk > 65)
        for n in range(hugging):
            angle += 2 * math.pi / hugging * rng.uniform(.7, 1.3)
            away = trunk + rng.uniform(2, 14)
            put("h%d" % n, rng.choice(HUG), x + away * math.cos(angle), y + away * math.sin(angle), rng.uniform(1.4, 2.3),
                lift=2)
        for n in range(rng.choices((1, 2, 3), (45, 40, 15))[0]):
            models, _, scale = rng.choices(AT_FOOT, [share for _, share, _ in AT_FOOT])[0]
            angle += rng.uniform(1.2, 2.9)
            away = trunk + rng.uniform(40, 130) * size
            put("s%d" % n, rng.choice(models), x + away * math.cos(angle), y + away * math.sin(angle), rng.uniform(*scale))
    return out


def clearings(seed, spots, start, reach):
    """[(x, y, radius)]: one around every ruin, then CLEARINGS more, apart from each other and from the start."""
    rng = random.Random(seed + 11)
    out = [(x, y, math.hypot(*group["half"]) + 250) for group, x, y, _ in spots]
    wanted = len(out) + CLEARINGS
    for _ in range(2000):
        if len(out) == wanted:
            break
        x, y = rng.uniform(-reach, reach), rng.uniform(-reach, reach)
        if math.dist((x, y), start) > 3000 and all(math.dist((x, y), (a, b)) > r + CLEAR + 1200 for a, b, r in out):
            out.append((x, y, CLEAR))
    return out


def trails(seed, places, start, shacks=0):
    """Winding tracks that join the start to every clearing: each to the nearest place already joined. The first
    `shacks` places have a building in the middle, so a track ends before it."""
    rng = random.Random(seed + 13)
    joined, left, out = [start], [(x, y) for x, y, _ in places], []
    while left:
        a, b = min(((a, b) for a in joined for b in left), key=lambda pair: math.dist(*pair))
        left.remove(b)
        joined.append(b)
        length = math.dist(a, b)
        side = ((a[1] - b[1]) / length, (b[0] - a[0]) / length)
        swing, waves = rng.uniform(-.12, .12) * length, rng.choice((1, 2))
        steps = max(2, int(length // 100))
        out.append([(a[0] + (b[0] - a[0]) * t + side[0] * swing * math.sin(math.pi * waves * t),
                     a[1] + (b[1] - a[1]) * t + side[1] * swing * math.sin(math.pi * waves * t))
                    for t in (n / steps for n in range(steps + 1))])
        track = out[-1]
        for x, y, radius in places[:shacks]:
            while len(track) > 2 and math.dist(track[0], (x, y)) < radius - 100:
                track.pop(0)
            while len(track) > 2 and math.dist(track[-1], (x, y)) < radius - 100:
                track.pop()
    return out


def from_trails(xs, ys, tracks):
    """Distance of each point from the nearest track."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    best = np.full(xs.shape, np.inf)
    for track in tracks:
        for (ax, ay), (bx, by) in zip(track, track[1:]):
            dx, dy = bx - ax, by - ay
            t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(xs - ax - t * dx, ys - ay - t * dy))
    return best


def thin(refs, places, tracks, rules):
    """Trees keep off trails and clearings, other growth only off the trails. `rules` numbers the ref ids."""
    if not refs:
        return refs
    xs, ys = np.array([r["pos"][0] for r in refs]), np.array([r["pos"][1] for r in refs])
    track = from_trails(xs, ys, tracks)
    tall = np.array([rules[int(r["id"][2:].split(".")[0])][0] in ("trees", "undergrowth") for r in refs])
    clear = np.zeros(len(refs), bool)
    for x, y, radius in places:
        clear |= np.hypot(xs - x, ys - y) < radius
    keep = (track > np.where(tall, TRAIL + 130, TRAIL + 20)) & ~(tall & clear)
    return [r for r, k in zip(refs, keep) if k]
