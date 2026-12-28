"""The Mayoral Shelter as a worldspace of its own: makes the ground and plan.json for a blank site.

    python -I cut.py <Fallout4.esm> <site> --name "Mayoral Shelter" --center -101760.4 -18438.6 --blank
    python layouts/mayoral_shelter.py <all bases .json> <site>      (this file)
    python -I generate.py ... ; python -I plugin.py ...

<all bases .json> is `esm.bases()` of Fallout4.esm, written as {"%08X" % form: base}.
Everything here is in metres, x east, y north, z up, from where the shelter's door stands in the Commonwealth.
Headings are in degrees, clockwise from north, as the game counts them.
"""
import json
import math
import os
import sys

import numpy as np

ORIGIN, M = (-102180.4, -15288.6, 7058.1), 70.0
DOOR = "o:0004914A"
rng = np.random.default_rng(11)

# ---- the plan ----
CLIFF = [(-24, 16), (-22.5, 4), (-22, -6), (-19, -19), (-9, -25), (2, -26.5), (6, -30), (4, -34.5), (-7, -37), (-9, -44),
         (-9, -56), (-11, -70), (-10, -84), (-13, -98), (-30, -122), (-140, -150), (-140, 30), (-32, 22)]
HILLS = [(-150, 34), (-62, 21), (-32, 18), (-22, 13), (-14.5, 12), (-12.8, 19), (26.8, 19), (28.5, 12), (34, 13), (52, 19),
         (74, 24), (150, 44)]
ROAD = [(-14, -420), (-10, -330), (2, -240), (8, -170), (6, -130), (7, -90), (6.6, -76), (4.8, -62), (8, -48), (12, -36),
        (13, -26), (12.6, -16), (10, -6), (8, 2)]
TILE = 256 / M                                  # the bunker kit's grid
MAIN = (7.0, 14.7)                              # middle of the tile with the way in
TURRETS = [("west", None), ("yard", (0.4, 2.2)), ("east", None)]
SYNTHS = [(-3, -14.4), (.8, -15.8), (4.6, -14.6), (21, -6), (24, -5)]
ARMOR = (14.5, -8)
COVER = [(-6.2, -15.4, -60), (-3.8, -17.6, -25), (-.8, -18.8, -8), (2.4, -18.8, 5), (5.4, -17.6, 28), (7.8, -15.4, 45),
         (19.5, -8.6, -5), (22.8, -8.4, 6), (25.8, -7, 35)]
CARS = [(5.5, -93, 12), (9.3, -86, -25), (8.6, -69, 18), (3, -60, -14), (12.5, -55, 28), (6.6, -46, -28), (12.6, -41, -22),
        (10.8, -32.5, 50), (15.5, -26, -20)]
BUS = (3.6, -76, 6)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(x, y, size, seed):
    table = np.random.default_rng(seed).uniform(-1, 1, (256, 256))
    x, y = np.asarray(x, float) / size, np.asarray(y, float) / size
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = smooth(0, 1, x - i), smooth(0, 1, y - j)
    at = lambda a, b: table[(i + a) % 256, (j + b) % 256]
    return (at(0, 0) * (1 - u) + at(1, 0) * u) * (1 - v) + (at(0, 1) * (1 - u) + at(1, 1) * u) * v


def inside(poly, x, y):
    c = np.zeros(np.shape(x), bool)
    for (ax, ay), (bx, by) in zip(poly, poly[-1:] + poly[:-1]):
        with np.errstate(divide="ignore", invalid="ignore"):
            c ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / ((by - ay) or 1e-9) + ax)
    return c


def away(line, x, y):
    d = np.full(np.shape(x), 1e9)
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
        d = np.minimum(d, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
    return d


def curve(points, step=4.0):
    """A smooth line through the points (Catmull-Rom)."""
    p = [points[0]] + list(points) + [points[-1]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        n = max(2, int(math.dist(b, c) / step))
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * b[i] + (c[i] - a[i]) * t + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * t * t
                                   + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * t ** 3) for i in (0, 1)))
    return out + [tuple(points[-1])]


ROADLINE = curve(ROAD)


def cliff_top(x, y):
    d = away(CLIFF + CLIFF[:1], x, y)
    # The tip of the spur is a little lower; the south end ramps down to the road, so the cliff can be walked onto.
    spur = smooth(-14, 2, x) * smooth(-46, -36, y)
    top = (10.5 + np.minimum(9, d * .22)) * (1 - spur) + 8 * spur
    return (top + noise(x, y, 9, 1) * .5) * smooth(-126, -84, y)


def height(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    fbm = lambda s, seed: noise(x, y, s, seed) * .6 + noise(x, y, s / 2.1, seed + 1) * .28 + noise(x, y, s / 4.3, seed + 2) * .12
    h = fbm(26, 20) * 2 - smooth(26, 95, x) * 8 + 1.2 * smooth(-25, -90, y)
    h = h * smooth(4, 11, away(ROADLINE, x, y)) + 1.2 * smooth(-25, -90, y) * (1 - smooth(4, 11, away(ROADLINE, x, y)))
    yard = 1 - smooth(17, 30, np.hypot((x - 7) * .85, y - 3))
    h = h * (1 - yard)
    mound = 1 - smooth(3.5, 9, np.hypot((x - 1) * .8, y + 14.5))
    h = np.maximum(h, 1.3 * mound)
    cd = np.where(inside(CLIFF, x, y), 1, -1) * away(CLIFF + CLIFF[:1], x, y) + fbm(5, 30) * .8
    h = h + smooth(-.4, 3.2, cd) * np.maximum(0, cliff_top(x, y) - h)
    line = np.interp(x, *zip(*HILLS))
    near = smooth(-20, -14, x) * (1 - smooth(28, 34, x))        # beside the bunker the hill is a clean, steep cut
    n = y - line + (1 - near) * fbm(9, 40) * 1.5
    hill = np.minimum(n * 2.6, 22 + (y - 12) * .2) + fbm(7, 50) * 1.4 * smooth(6, 14, n)
    # The floors of the rooms lie a little above the ground.
    rooms = (np.abs(y - 15) < 3.2) & (np.abs(x - 8.8) < 4.5) | (np.abs(y - 7.4) < 2.2) & (np.abs(np.abs(x - 7) - 14.6) < 2.2)
    h = h - .2 * rooms
    return np.where(n > 0, h + np.maximum(hill, 0), h)


class Site:
    def __init__(self, bases, folder):
        self.all, self.folder = bases, folder
        self.key = {}
        for k, b in bases.items():
            self.key.setdefault(b["edid"], k)
        self.refs, self.used = [], {}

    def add(self, name, x, y, z, heading=0.0, scale=1.0, tilt=(0.0, 0.0), ref=None, tag=None):
        key = self.key[name]
        self.used[key] = self.all[key]
        r = {"id": ref or "p:%d" % (len(self.refs) + 1), "base": key,
             "pos": [round(ORIGIN[i] + M * float(v), 1) for i, v in enumerate((x, y, z))],
             "rot": [round(math.radians(v), 4) for v in (*tilt, heading % 360)], "scale": round(float(scale), 3),
             "source": "plan"}
        if tag:
            r["tag"] = tag
        self.refs.append(r)
        return r

    def on_ground(self, name, x, y, heading=0.0, scale=1.0, sink=0.0, **kw):
        return self.add(name, x, y, float(height(x, y)) - sink, heading, scale, **kw)


def turned(x, y, heading):
    t = math.radians(heading)
    return x * math.cos(t) + y * math.sin(t), -x * math.sin(t) + y * math.cos(t)


SIDES = {"N": (0, 1, 0), "E": (1, 0, 90), "S": (0, -1, 180), "W": (-1, 0, 270)}
# The corner clockwise after each side has its piece turned by that side's heading plus 90, seen from the tile.
CORNERS = {"NW": (-1, 1, 0), "NE": (1, 1, 90), "SE": (1, -1, 180), "SW": (-1, -1, 270)}


def shell(site, tiles, z=0.0, walls=None, skip=(), inner=None, tag="bunker"):
    """Outside of a building on the kit's grid. `inner` maps a tile to an inside corner piece's heading, which
    brings the roof and one wall of its tile."""
    walls, inner, half = walls or {}, inner or {}, TILE / 2
    for (c, r) in tiles:
        x, y = MAIN[0] + c * TILE, MAIN[1] + r * TILE
        gone = None
        if (c, r) in inner:
            site.add("BunExtCorIn01", x, y, z, inner[c, r], tag=tag)
            gone = {0: "W", 90: "N", 180: "E", 270: "S"}[inner[c, r]]
        else:
            site.add("BunExtMid01", x, y, z, tag=tag)
        open_ = {s for s, (dx, dy, _) in SIDES.items() if (c + dx, r + dy) not in tiles}
        for s in sorted(open_):
            if s != gone and (c, r, s) not in skip:
                dx, dy, turn = SIDES[s]
                site.add(walls.get((c, r, s), "BunExtWall01"), x + dx * half, y + dy * half, z, turn, tag=tag)
        for name, (dx, dy, turn) in CORNERS.items():
            if set(name) <= open_ and (c, r, name) not in skip:
                site.add(walls.get((c, r, name), "BunExtCorOut01"), x + dx * half, y + dy * half, z, turn, tag=tag)


def bunker(site):
    # The way in stands at tile (0, 0). Behind it is the shelter's own entrance room, moved here and turned to the south.
    main = {(c, r) for c in range(-2, 3) for r in (0, 1)}
    shell(site, main, walls={(0, 0, "S"): "BunExtWallExSm01"})
    old = (2.95, -4.35)
    room = [("BunIntCorOut01", 2.99, -.69, 270), ("BunIntCorInExSm01", 1.17, 1.16, 270), ("BunIntCorIn01", 4.76, -6.19, 180),
            ("BunIntWall01", 3.0, 1.14, 0), ("BunIntCorIn01", 1.17, 1.16, 0), ("BunIntWall01", 4.78, -4.36, 270),
            ("BunIntCorIn01", 4.76, -6.19, 270), ("BunIntCorIn01", 4.83, 1.12, 90), ("BunIntWall01", 4.81, -.71, 90),
            ("BunIntWallExSm01", 4.78, -4.36, 90)]
    for name, x, y, turn in room:
        dx, dy = turned(x - old[0], y - old[1], 90)
        site.add(name, MAIN[0] + dx, MAIN[1] + dy, 0, turn + 90, tag="entrance room")
    dx, dy = turned(-old[0], -old[1], 90)
    site.add("UtilMetalDoorLoad01", MAIN[0] + dx, MAIN[1] + dy, 0, math.degrees(.7946) + 90, ref=DOOR, tag="shelter door")
    # Covered passages: the same kit let into the ground, so their roofs are lower.
    shell(site, {(-3, 0), (-4, 0), (-4, -1)}, -1.7, skip={(-3, 0, "E"), (-4, -1, "S"), (-4, -1, "SE"), (-4, -1, "SW")},
          inner={(-4, -1): 180}, tag="passage")
    shell(site, {(3, 0), (4, 0), (4, -1)}, -1.7, skip={(3, 0, "W"), (4, -1, "S"), (4, -1, "SE"), (4, -1, "SW")},
          inner={(3, 0): 270}, tag="passage")
    tops = {}
    for side, c, way_in in (("west", -4, "SE"), ("east", 4, "SW")):
        tag, r, half = side + " outbuilding", -2, TILE / 2
        x, y = MAIN[0] + c * TILE, MAIN[1] + r * TILE
        shell(site, {(c, r)}, 0, tag=tag, walls={
            **{(c, r, s): "BunExtWallWin01" for s in "ESW"}, **{(c, r, k): "BunExtCorOut02" for k in CORNERS},
            (c, r, way_in): "BunExtCorOutExSm01"})
        site.add("BunIntMid01", x, y, 0, tag=tag)
        for s, (dx, dy, turn) in SIDES.items():
            site.add("BunIntWall01" if s == "N" else "BunIntWallWin01", x + dx * half, y + dy * half, 0, turn, tag=tag)
        for k, (dx, dy, turn) in CORNERS.items():
            site.add("BunIntCorInExSm01" if k == way_in else "BunIntCorIn02", x + dx * half, y + dy * half, 0, turn, tag=tag)
        dx, dy, turn = CORNERS[way_in]
        out = turned(-80 / M, 80 / M, turn)
        site.add("BunExtDoor01", x + dx * half + out[0], y + dy * half + out[1], 0, turn + 315, tag=tag)
        tops[side] = x, y
    return tops


def face(site, line, top_of, foot_of, tag, step=8.0):
    """Rock faces along the edge of a drop. `line` runs with the drop on its left hand side."""
    done = 0.0
    lengths = [math.dist(a, b) for a, b in zip(line, line[1:])]
    at, total = step / 2, sum(lengths)
    while at < total:
        s = at
        for (a, b), n in zip(zip(line, line[1:]), lengths):
            if s <= n:
                break
            s -= n
        x, y = a[0] + (b[0] - a[0]) * s / n, a[1] + (b[1] - a[1]) * s / n
        ahead = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
        out = turned(0, 1, ahead - 90)
        top, foot = float(top_of(x - out[0] * 3, y - out[1] * 3)), float(foot_of(x + out[0] * 5, y + out[1] * 5))
        z, row = top - 4.6, 0
        # RockBlastedForestCliff02: 23 m long, 10 m high, faces its own south.
        while top - foot > 3 and (row == 0 or z + 4.5 > foot):
            sc = rng.uniform(.8, 1.0)
            # Near the road, small enough to stay off it.
            along = turned(0, 1, ahead)
            while sc > .3 and min(float(away(ROADLINE, np.array(x + k * along[0] * sc * 11.5 + out[0] * 3 * sc),
                                             np.array(y + k * along[1] * sc * 11.5 + out[1] * 3 * sc))) for k in (-1, 0, 1)) < 6.5:
                sc -= .05
            site.add("RockBlastedForestCliff0%d" % (2 if rng.random() < .7 else 1), x + out[0] * (row * .9 - .8) + rng.normal(0, .3),
                     y + out[1] * (row * .9 - .8) + rng.normal(0, .3), z, ahead - 90 - 180 + rng.uniform(-9, 9), sc, tag=tag)
            z, row = z - 6.5, row + 1
        at += step
        done += step
    return done


def main():
    bases, folder = json.load(open(sys.argv[1])), sys.argv[2]
    site = Site(bases, folder)
    path = lambda name: os.path.join(folder, name)
    grid = json.load(open(path("terrain.json")))["near"]
    xs = (grid["origin"][0] + grid["step"] * np.arange(grid["cols"]) - ORIGIN[0]) / M
    ys = (grid["origin"][1] + grid["step"] * np.arange(grid["rows"]) - ORIGIN[1]) / M
    ground = height(*np.meshgrid(xs, ys))
    np.round(ground * M + ORIGIN[2]).astype("<i2").tofile(path("terrain_near.bin"))

    tops = bunker(site)
    lights = []
    for name, spot in TURRETS:
        x, y = spot or tops[name]
        z = 5.0 if name in tops else float(height(x, y))
        site.add("LS_CreatureTurret", x, y - (0 if spot else .6), z, 180, tag="stand-in: heavy turret")
        for k in (-1, 1):
            if spot:
                site.add("JerseyBarricade01", x + k * 1.2, y - 1.9, z, k * 8)
            else:
                lights.append((x + k * 1.6, y - 1.9, z, name, k))
    aims = {("west", -1): (-31, -30, 10), ("west", 1): (6, -46, 1), ("east", -1): (9, -62, 1), ("east", 1): (47, -26, -2)}
    plan_lights = []
    for x, y, z, name, k in lights:
        tx, ty, tz = aims[name, k]
        turn = math.degrees(math.atan2(tx - x, ty - y))
        lamp = site.add("Spotlight45deg_Off", x, y, z, turn, tag="spotlight, off until combat begins")
        plan_lights.append({"lamp": lamp["id"], "aim": [round(ORIGIN[i] + M * v, 1) for i, v in enumerate((tx, ty, tz))]})

    for x, y, turn in COVER:
        site.on_ground("SandbagWall01", x, y, turn, tag="cover", sink=-.1)
    for i, (x, y, turn) in enumerate(CARS):
        site.on_ground("CarCoupe0%d_Static" % (i % 5 + 1), x, y, turn + 90, tag="car hulk", sink=-.12)
    site.on_ground("Bus01_Static", *BUS[:2], BUS[2] + 90, tag="car hulk", sink=-.12)

    edge = CLIFF[:13]
    face(site, edge, height, height, "cliff")
    face(site, [(-23, 14.5), (-32, 19), (-60, 21)], lambda x, y: height(x, y) + 5, height, "hills", 12)
    face(site, [(74, 26.5), (52, 21.5), (35, 15.5), (29, 13)], lambda x, y: height(x, y) + 5, height, "hills", 12)
    # Loose rock at the foot of the drops.
    steepness = lambda x, y: math.hypot(*(float(height(x + a, y + b) - height(x - a, y - b)) / 2 for a, b in ((1, 0), (0, 1))))
    keep_out = lambda x, y, r: any(math.dist((x, y), p[:2]) < r for p in [*COVER, *CARS, *SYNTHS, ARMOR, BUS])
    in_yard = lambda x, y: -17 < x < 31 and -4 < y < 24 or math.hypot(x - 5, y + 9) < 13
    road = lambda x, y: float(away(ROADLINE, np.array(x), np.array(y)))
    placed = []

    def scatter(names, count, where, gap, sink=0.0, scale=(.85, 1.2), tag=None):
        n = 0
        for _ in range(count * 60):
            if n == count:
                break
            x, y = rng.uniform(-94, 106), rng.uniform(-145, 54)
            if math.hypot(x - 6, y + 45) > 100 or not where(x, y) or in_yard(x, y) or keep_out(x, y, 3) \
                    or any(abs(x - a) < gap + g and abs(y - b) < gap + g and math.hypot(x - a, y - b) < (gap + g) / 2
                           for a, b, g in placed):
                continue
            placed.append((x, y, gap))
            site.on_ground(names[rng.integers(len(names))], x, y, rng.uniform(0, 360), rng.uniform(*scale), sink, tag=tag)
            n += 1
        return n

    cliff_d = lambda x, y: float(away(CLIFF + CLIFF[:1], np.array(x), np.array(y))) * (1 if inside(CLIFF, np.array(x), np.array(y)) else -1)
    hill_d = lambda x, y: y - float(np.interp(x, *zip(*HILLS)))
    forest = lambda x, y: x > 28 + 3 * float(noise(y, 0, 9, 5)) and hill_d(x, y) < -2 and road(x, y) > 9
    foot = lambda x, y: -4.5 < cliff_d(x, y) < -.5 and road(x, y) > 6.5 and y > -92
    scatter(["RockL01", "RockBlastedForestBoulder01", "RockBlastedForestBoulder03"], 16, foot, 6, .5, (.45, .8), "rock")
    scatter(["RockM01", "RockM02", "RockM03", "RockM04", "RockBoulder02"], 60, foot, 2, .15, tag="rock")
    trees = ["TreeElmForest01Static", "TreeElmForest02Static", "TreeMapleForest3", "TreeMapleForest4", "TreeMapleForest5",
             "TreeBlastedForestBurntUpright01", "TreeBlastedForestBurntUpright02", "TreeBlastedForestBurntUpright03"]
    print(scatter(trees, 260, forest, 4.4, .15, tag="tree"), "forest trees")
    brush = ["DeadShrub02", "DeadShrub05", "HollyShrub02", "HollyShrub03", "TreeElmUndergrowth01Static", "TreeCedarShrub01",
             "TreeBlastedForestBurntStump01", "TreeBlastedForestBurntFallen02_Bottom", "RockM03"]
    print(scatter(brush, 260, forest, 2.4, .1, tag="brush"), "forest brush")
    scatter(["BlastedForestLeafPile01", "RockBlastedForestRocksRubble02"], 90, forest, 1.5, 0, tag="litter")
    # The cliff top stays open near its edge: a few stones to shoot over, trees only further back.
    scatter(["RockL01", "RockBlastedForestBoulder03", "RockM04"], 16, lambda x, y: 3 < cliff_d(x, y) < 11 and y > -86, 9, .9, (.35, .55), "cliff cover")
    scatter(trees, 80, lambda x, y: cliff_d(x, y) > 17 and steepness(x, y) < .8, 7, .15, tag="tree")
    scatter(trees, 60, lambda x, y: hill_d(x, y) > 9, 6, .3, tag="tree")
    open_ = lambda x, y: road(x, y) > 6.5 and cliff_d(x, y) < -1 and hill_d(x, y) < -1 and not forest(x, y)
    scatter(["Bramble02", "Bramble03", "DeadShrub01", "DeadShrub03", "HollyShrub01", "RockM02"], 110, open_, 3, .05, tag="brush")
    scatter(["Bramble04", "DeadShrub02", "HollyShrub01", "TreeCedarShrub02"], 120, lambda x, y: cliff_d(x, y) > 5 and steepness(x, y) < .8, 4, .05, tag="brush")

    # People stand in as figures, so the place can be judged on foot before there is any AI in it.
    for i, (x, y) in enumerate(SYNTHS):
        site.on_ground(("SynthGen2", "SynthGen2Armored", "SynthGen2Partial")[i % 3], x, y, 180, tag="stand-in: synth")
    site.on_ground("PowerArmorFurnitureT51", *ARMOR, 180, tag="stand-in: power armor")

    world = lambda x, y: [round(ORIGIN[0] + M * x), round(ORIGIN[1] + M * y)]
    json.dump({"remove": [DOOR], "refs": site.refs, "roads": [[world(*p) for p in reversed(ROADLINE)]],
               "events": [{"when": "combat begins", "do": "switch the spotlights on", "lights": plan_lights},
                          {"when": "combat begins", "do": "power armor walks down the road at the player"}]},
              open(path("plan.json"), "w"), separators=(",", ":"))
    objects = json.load(open(path("objects.json")))
    for k, b in site.used.items():
        objects["bases"].setdefault(k, dict(b, category="other"))
    json.dump(objects, open(path("objects.json"), "w"), separators=(",", ":"))
    info = json.load(open(path("site.json")))
    x, y = 6.5, -112
    info["arrival"] = {"pos": [*world(x, y), round(ORIGIN[2] + M * float(height(x, y)))], "heading": 0.0}
    json.dump(info, open(path("site.json"), "w"), separators=(",", ":"))
    print(len(site.refs), "refs")


if __name__ == "__main__":
    main()
