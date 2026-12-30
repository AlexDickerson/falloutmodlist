"""The forest: the plain's generator with trees, undergrowth, leaf litter, and trails between clearings.

An encounter needs ground to move through, so the wood is not even: trails run from the arrival point to a few
clearings (the ruins stand in some of them), and trees keep off both.
"""
import math
import random

import numpy as np

SITE = {"id": "Forest", "name": "Test Forest", "worldspace": "IronManForest"}
RUINS = 3
CLEARINGS = 3           # besides the ruins' own
CLEAR = 900             # radius of a clearing
TRAIL = 110             # half width of the bare track

# name, models, per cell, closest to another (units), scale range, per clump, clump radius (units)
PLANTS = [
    ("undergrowth", ["TreeElmUndergrowth01Static", "TreeElmUndergrowth02Static", "TreeCedarShrub02",
                     "TreeCedarShrub03"], 10, 150, (.6, 1.2), 6, 500),
    ("shrubs", ["ShrubGroupSmall01", "ShrubGroupMedium02", "ShrubGroupMedium03", "DeadShrub01", "DeadShrub03"],
     8, 180, (.5, 1.1), 5, 450),
    ("brambles", ["Bramble01", "Bramble02", "Bramble03"], 8, 130, (.5, 1.2), 6, 400),
    ("litter", ["BranchPileBark01", "BranchPile01", "TreefallenBranch01", "TreefallenBranch02", "LeafPile01",
                "LeafPile02"], 8, 120, (.6, 1.2), 4, 350),
    ("tufts", ["DriedGrassCluster01", "DriedGrassCluster03", "DriedGrassCluster04", "DriedGrassCluster05",
               "DriedGrassCluster06"], 12, 50, (.6, 1.3), 7, 400),
    ("stones", ["RockS01", "RockBoulder01", "RockBoulder02"], 3, 90, (.3, 1.0), 4, 260),
]
TALL = [
    ("trees", ["TreeMapleForest1", "TreeMapleForest2", "TreeMapleForest3", "TreeMapleForest4", "TreeMapleForest5",
               "TreeMapleForest6", "TreeElmForest01Static", "TreeElmForest02Static"], 17, 260, (.7, 1.1), 9, 1100),
    ("stumps and logs", ["TreeStump01", "TreeStump02", "TreeLog01", "TreeBlastedForestBurntFallen01"],
     2, 300, (.7, 1.1), 3, 600),
]

SOIL = [68, 52, 38]
BASE = "IronManForestFloor"
PATCHES = [
    ("IronManShortGrass", 1400, .22, 0),
    ("IronManMidGrass", 900, .18, 1),
    ("IronManStony", 700, .05, 2),
]
FLOOR = [("BlastedForestTwigsObj01", .7, 1), ("DriedGrassLongObj01", .45, .5)]
FLOOR_LIKE = "LFallenLeaves01"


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


def trails(seed, places, start):
    """Winding tracks that join the start to every clearing: each to the nearest place already joined."""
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
