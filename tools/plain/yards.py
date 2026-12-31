"""Yards for the houses along suburb roads, from rules and the map's seed: a fenced lot with a gate to the street and
a path from it to the house, a shed and clutter behind, a mailbox by the road, and dead growth and rubbish on the
ground left between lots. All pieces are the game's own.

Lots are worked out in each house's road frame: t runs along the road, d away from its middle line.
"""
import math
import random

import numpy as np

import forest
import ruins
import suburb

FRONT = 170             # road edge to the front fence; poles and lamps stand at 90
SIDE, BACK = 600, 700   # most a lot reaches past its house
SHORT = ["PicketFenceB_Short01", "PicketFenceB_Short02", "PicketFenceB_Short03", "PicketFenceB_Short04"]
LONG = ["PicketFenceB_Long01", "PicketFenceB_Long02"]
BOARDS = ["FenceWoodStr01", "FenceWoodStr02", "FenceWoodStr03"]     # their origin is at one end
GATE, GATE_WIDTH = "PicketFenceB_PW_GateOpen01", 146
PATH, PATH_STEP = "FootPath_Short01", 146
MAILBOX, FLAMINGO, BIN = "SanctuaryMailboxStatic_UseSparingly", "LawnFlamingo01Static", "TrashCanMetal"
# Sheds with the heading their doorway faces, in their own frame.
SHEDS = [("ShackMetalPrefabCompleteSm01", math.pi), ("ShackMetalPrefabCompleteSm02", math.pi),
         ("workshop_ShackPrefabCompleteSm01", 3 * math.pi / 2)]
# Behind a house: (name, weight). At most one of each to a lot.
BACKYARD = [("PicnicTable02Static", 3), ("PlaygroundSwingSet03", 2), ("Prewar_Grill", 2), ("Doghouse01", 2),
            ("Lawnmower01", 2), ("TirePile01", 1), ("DebrisWoodPile02", 2), ("DebrisWoodPileSm01", 2),
            ("TrashEdge02", 2), (BIN, 2)]
# On the ground no lot took.
WASTE = [("DeadShrub01", 5), ("DeadShrub02", 5), ("DeadShrub03", 4), ("HedgeRowGS03", 3), ("DebrisWoodPileSm02", 2),
         ("DebrisWoodPileSm04", 2), ("TrashEdge01", 2), ("TrashEdge04", 1), ("TirePile01", 1)]
WASTE_STEP, WASTE_SHARE = 330, .5


def names():
    out = SHORT + LONG + BOARDS + [GATE, PATH, MAILBOX, FLAMINGO, BIN]
    return out + [n for n, _ in SHEDS + BACKYARD + WASTE]


def rect(bounds, x, y, heading, scale=1.0):
    """(x1, y1, x2, y2) on the ground around a turned piece."""
    pts = [ruins.turned(u * scale, v * scale, heading) for u in (bounds[0], bounds[3]) for v in (bounds[1], bounds[4])]
    xs, ys = [x + p[0] for p in pts], [y + p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def hits(a, rects, by=6):
    return any(a[0] < b[2] - by and b[0] < a[2] - by and a[1] < b[3] - by and b[1] < a[3] - by for b in rects)


def pick(rng, weighted):
    return rng.choices([n for n, _ in weighted], [w for _, w in weighted])[0]


class Yards:
    def __init__(self, m, spots, every, forms, ground, road_half, solid=()):
        self.m, self.spots, self.every, self.forms = m, spots, every, forms
        self.solid = list(solid)        # other buildings: no yard runs into them
        self.ground, self.half = ground, road_half
        self.out, self.taken, self.fences = {}, [], []
        self.walls = []         # building pieces near the ground: what a path stops at
        self.doors = []         # per spot
        for group, x, y, turn in spots:
            doors = []
            for r in ruins.placed([(group, x, y, turn)], [0.0]):
                base = every[int(r["base"], 16)]
                px, py, pz = r["pos"]
                area = rect(base["bounds"], px, py, r["rot"][2], r["scale"])
                low, high = pz + base["bounds"][2] * r["scale"], pz + base["bounds"][5] * r["scale"]
                if low > 150 or high < 20:
                    continue
                self.taken.append(area)
                model = (base["model"] or "").lower()
                if model.startswith("architecture\\"):
                    self.walls.append(area)
                if base["type"] == "DOOR" and low < 100:
                    doors.append((px, py))
            self.doors.append(doors)

    def bounds(self, name):
        return self.every[int(self.forms[name], 16)]["bounds"]

    def road(self, x, y):
        return float(self.m.road_distance(np.array(x), np.array(y)))

    def put(self, name, x, y, heading, lift=0.0, check=True, swap=None):
        area = rect(self.bounds(name), x, y, heading)
        if check:
            corners = [(area[i], area[j]) for i in (0, 2) for j in (1, 3)]
            if hits(area, self.taken) or min(self.road(*c) for c in corners) < 40 or not all(self.m.has(*c) for c in corners):
                return False
        ident = "y:%s:%d_%d" % (name, round(x), round(y))
        ref = {"id": ident, "base": self.forms[name], "pos": [round(x, 1), round(y, 1), round(self.ground(x, y) + lift, 1)],
               "rot": [0.0, 0.0, round(heading % (2 * math.pi), 4)], "scale": 1.0, "source": "yard"}
        if swap:
            ref["swap"] = swap
        self.out[ident] = ref
        self.taken.append(area)
        return True

    def fence(self, rng, a, b, style):
        """Fence pieces from a to b. A stretch that would run into something, or that a neighbor already fenced, is
        left open, and now and then one has fallen."""
        length = math.dist(a, b)
        if length < 60:
            return
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        t = 0.0
        while t < length - 60:
            name = rng.choice(BOARDS if style == "boards" else LONG if length - t > 250 and rng.random() < .3 else SHORT)
            size = 265 if name in LONG else 128
            mid = (a[0] + u[0] * (t + size / 2), a[1] + u[1] * (t + size / 2))
            t += size
            if t > length + 70 or rng.random() < .07:
                continue
            along = 0 if abs(u[0]) > abs(u[1]) else 1
            if any(k == along and abs(mid[1 - along] - p[1 - along]) < 110 and abs(mid[along] - p[along]) < (size + s) / 2 - 20
                   for p, k, s in self.fences):
                continue
            heading = math.atan2(-u[1], u[0])       # turns the piece's own x along the fence
            at = (mid[0] - u[0] * size / 2, mid[1] - u[1] * size / 2) if style == "boards" else mid
            area = rect(self.bounds(name), *at, heading)
            if hits(area, self.taken, 20) or self.road(*mid) < 100 or not self.m.has(*mid):
                continue
            self.put(name, *at, heading, lift=-6.0 if style == "boards" else 0.0, check=False)
            self.taken.pop()                        # pieces of one fence may touch; keep others off with the middle line
            self.taken.append((area[0] + 4, area[1] + 4, area[2] - 4, area[3] - 4))
            self.fences.append((mid, along, size))

    def frame(self, number):
        """The house's road frame: the point on the road line level with it, along, away, and its half sizes."""
        group, x, y, turn = self.spots[number]
        # On a corner the nearest road may run past the house's side: its yard opens to the road its front faces.
        front = suburb.front(group)
        faces = None if front is None else (math.sin(front + turn), math.cos(front + turn))
        best = None
        lines = [(a, b, self.half) for a, b, _ in self.m.roads]
        lines += [(a, b, half) for points, half in self.m.dirt for a, b in zip(points, points[1:])]
        for a, b, half in lines:
            length = math.dist(a, b)
            if not length:
                continue
            u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
            t = max(0.0, min(length, (x - a[0]) * u[0] + (y - a[1]) * u[1]))
            foot = (a[0] + u[0] * t, a[1] + u[1] * t)
            away = math.dist(foot, (x, y))
            behind = faces is not None and (foot[0] - x) * faces[0] + (foot[1] - y) * faces[1] < .7 * away
            if best is None or (behind, away - half) < best[:2]:
                best = (behind, away - half, foot, u, half, away)
        _, _, foot, u, half, away = best
        n = ((x - foot[0]) / away, (y - foot[1]) / away)
        ex, ey = ruins.turned(1, 0, turn), ruins.turned(0, 1, turn)
        hw, hh = group["half"]
        wide = hw * abs(ex[0] * u[0] + ex[1] * u[1]) + hh * abs(ey[0] * u[0] + ey[1] * u[1])
        deep = hw * abs(ex[0] * n[0] + ex[1] * n[1]) + hh * abs(ey[0] * n[0] + ey[1] * n[1])
        return {"foot": foot, "u": u, "n": n, "half": half, "d": away, "wide": wide, "deep": deep}

    def lots(self):
        """One rectangle per house: front fence line to back, and from side to side, stopping at roads, at other houses
        and at lots already laid."""
        frames = [self.frame(i) for i in range(len(self.spots))]
        done = []                       # world rectangles
        out = []
        for number, f in enumerate(frames):
            (fx, fy), u, n = f["foot"], f["u"], f["n"]
            # Bound now: each lot keeps its own frame.
            at = lambda t, d, fx=fx, fy=fy, u=u, n=n: (fx + u[0] * t + n[0] * d, fy + u[1] * t + n[1] * d)
            others = [s for i, s in enumerate(self.spots) if i != number] + self.solid

            def free(points):
                for p in points:
                    if self.road(*p) < FRONT - 20 or not self.m.has(*p):
                        return False
                    if any(ruins.inside(np.array(p[0]), np.array(p[1]), g, x, y, turn) < 40 for g, x, y, turn in others):
                        return False
                    if any(a[0] + 20 < p[0] < a[2] - 20 and a[1] + 20 < p[1] < a[3] - 20 for a in done):
                        return False
                return True

            d0 = f["half"] + FRONT
            t0, t1, d1 = -f["wide"] - SIDE, f["wide"] + SIDE, f["d"] + f["deep"] + BACK
            # A road behind: share the ground with the lots that face it.
            for d in np.arange(f["d"] + f["deep"], d1 + 2000, 64):
                if self.road(*at(0, d)) < 0:
                    d1 = min(d1, max(f["d"] + f["deep"] - 100, (d + f["half"]) / 2))
                    break
            # Neighbors on the same side of the same road: meet half way.
            for g in frames:
                if g is f or g["n"][0] * n[0] + g["n"][1] * n[1] < .9:
                    continue
                gx, gy = g["foot"][0] + g["n"][0] * g["d"], g["foot"][1] + g["n"][1] * g["d"]
                t, d = (gx - fx) * u[0] + (gy - fy) * u[1], (gx - fx) * n[0] + (gy - fy) * n[1]
                if abs(d - f["d"]) > 1500:
                    continue
                if t > 0:
                    t1 = min(t1, (f["wide"] + t - g["wide"]) / 2)
                else:
                    t0 = max(t0, (-f["wide"] + t + g["wide"]) / 2)
            for _ in range(60):
                line = np.linspace(d0, d1, 12)
                moved = False
                if not free([at(t0, d) for d in line]) and t0 < -f["wide"] + 100:
                    t0, moved = t0 + 64, True
                if not free([at(t1, d) for d in line]) and t1 > f["wide"] - 100:
                    t1, moved = t1 - 64, True
                if not free([at(t, d1) for t in np.linspace(t0, t1, 12)]) and d1 > f["d"]:
                    d1, moved = d1 - 64, True
                if not moved:
                    break
            a, b = at(t0, d0), at(t1, d1)
            done.append((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
            out.append(dict(f, t0=t0, t1=t1, d0=d0, d1=d1, number=number, area=done[-1], at=at))
        return out

    def lay(self, rng, lot):
        at, u, n = lot["at"], lot["u"], lot["n"]
        t0, t1, d0, d1 = lot["t0"], lot["t1"], lot["d0"], lot["d1"]
        x, y = self.spots[lot["number"]][1:3]
        # The gate lines up with the door nearest the road, else with the middle of the house.
        fx, fy = lot["foot"]
        doors = sorted(self.doors[lot["number"]], key=lambda p: (p[0] - fx) * n[0] + (p[1] - fy) * n[1])
        gate = (doors[0][0] - fx) * u[0] + (doors[0][1] - fy) * u[1] if doors else 0.0
        gate = max(t0 + 200, min(t1 - 200, gate))
        inward = math.atan2(n[0], n[1])             # turns the gate's own +y into the yard
        self.put(GATE, *at(gate, d0), inward, check=False)
        half_gate = GATE_WIDTH / 2
        # The path, from the road's shoulder through the gate up to the first wall.
        d = lot["half"] + 20 + PATH_STEP / 2
        along_n = math.atan2(-n[1], n[0])
        while d < lot["d"]:
            p = at(gate, d + PATH_STEP / 2 - 20)
            if any(a[0] < p[0] < a[2] and a[1] < p[1] < a[3] for a in self.walls):
                break
            self.put(PATH, *at(gate, d), along_n, lift=2.0, check=False)
            self.taken.pop()
            d += PATH_STEP - 4
        # Nothing else on the path.
        a, b = at(gate - 60, lot["half"]), at(gate + 60, d)
        self.taken.append((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))

        front = "picket"
        rest = "boards" if rng.random() < .45 else "picket"
        self.fence(rng, at(t0, d0), at(gate - half_gate, d0), front)
        self.fence(rng, at(gate + half_gate, d0), at(t1, d0), front)
        self.fence(rng, at(t0, d0), at(t0, d1), rest)
        self.fence(rng, at(t1, d0), at(t1, d1), rest)
        self.fence(rng, at(t0, d1), at(t1, d1), rest)

        # By the road, outside the fence.
        face = math.atan2(-n[0], -n[1])             # the heading from the house to the road
        self.put(MAILBOX, *at(gate + 130, lot["half"] + 110), face)
        if rng.random() < .35:
            self.put(BIN, *at(gate - rng.uniform(160, 320), lot["half"] + 110), rng.uniform(0, 6.28))
        if rng.random() < .2:
            self.put(FLAMINGO, *at(gate + rng.choice((-1, 1)) * rng.uniform(150, 350), d0 + rng.uniform(70, 160)),
                     face + rng.gauss(0, .4))

        back = lot["d"] + lot["deep"] * .3           # from here to the back fence is the back yard
        if rng.random() < .9:
            name, door = rng.choice(SHEDS)
            b = self.bounds(name)
            reach = max(abs(v) for v in (b[0], b[1], b[3], b[4])) + 30
            # The deepest spot that is clear: along the back fence first, then up the sides.
            spots = [(d, t) for d in np.arange(d1 - reach, lot["d"] - lot["deep"] * .3, -96)
                     for t in (t0 + reach, t1 - reach, t0 + reach + 250, t1 - reach - 250, (t0 + t1) / 2)
                     if t0 + reach <= t <= t1 - reach]
            for d, t in spots:
                if self.put(name, *at(t, d), face - door):
                    break
        wanted, got, seen = rng.randint(3, 7), 0, set()
        for _ in range(60):
            if got == wanted:
                break
            name = pick(rng, BACKYARD)
            if name in seen:
                continue
            d = rng.uniform(min(back, d1 - 150), d1 - 90) if rng.random() < .75 else rng.uniform(d0 + 200, d1 - 90)
            turned = face + rng.choice((0, 1, 2, 3)) * math.pi / 2 + rng.gauss(0, .2)
            if self.put(name, *at(rng.uniform(t0 + 90, t1 - 90), d), turned):
                got, _ = got + 1, seen.add(name)
        # Dead growth along the side fences and against the house.
        for _ in range(int((t1 - t0 + d1 - d0) / 300)):
            t, d = rng.choice(((t0 + 80, rng.uniform(d0, d1)), (t1 - 80, rng.uniform(d0, d1)), (rng.uniform(t0, t1), d1 - 80),
                               (rng.uniform(t0, t1), d0 + 80)))
            name = pick(rng, WASTE[:4])
            self.put(name, *at(t, d), rng.uniform(0, 6.28), lift=-6.0,
                     swap="IronManPlainBrown" if name.startswith("DeadShrub") else None)

    def waste(self, seed, lots):
        """Dead growth and rubbish on the suburb ground that no lot took."""
        rng = random.Random(seed + 29)
        x0, y0, x1, y1 = self.m.box
        areas = [lot["area"] for lot in lots]
        built = sum(self.m.weight.get(k, 0) for k in ("suburb", "town"))
        for gx in np.arange(x0, x1, WASTE_STEP):
            for gy in np.arange(y0, y1, WASTE_STEP):
                x, y = gx + rng.uniform(0, WASTE_STEP), gy + rng.uniform(0, WASTE_STEP)
                name, luck, heading = pick(rng, WASTE), rng.random(), rng.uniform(0, 6.28)
                if (luck > WASTE_SHARE or not self.m.has(x, y) or self.m.at(built, x, y) < .6
                        or any(ruins.inside(np.array(x), np.array(y), *s) < 60 for s in self.solid)
                        or self.road(x, y) < 180 or any(a[0] < x < a[2] and a[1] < y < a[3] for a in areas)):
                    continue
                self.put(name, x, y, heading, lift=-6.0, swap="IronManPlainBrown" if name.startswith("DeadShrub") else None)


def place(m, spots, every, forms, ground, road_half, solid=()):
    """(refs of every yard, their pieces' ground rectangles, the lots' rectangles). `spots` are the houses along roads,
    as painted.lots gives them."""
    if not spots:
        return [], [], []
    yards = Yards(m, spots, every, forms, ground, road_half, solid)
    lots = yards.lots()
    for lot in lots:
        yards.lay(random.Random("%d %d %d" % (m.seed, round(lot["foot"][0]), round(lot["foot"][1]))), lot)
    yards.waste(m.seed, lots)
    return list(yards.out.values()), [r for r in yards.taken], [lot["area"] for lot in lots]
