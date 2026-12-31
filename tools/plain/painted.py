"""A painted map: zones of any shape are each filled by their kind's rules, with roads and an optional height map.

The map folder (the painter writes it):
    map.json   {"cells": N, "sw": [cx, cy], "seed": int, "legend": {"1": {"kind": "plain", "density": 1.0}},
                "roads": [{"type": "paved" | "dirt", "width": units, "points": [[x, y], ...]}],
                "height": {"min": units, "max": units},   only with height.png
                "arrival": [x, y]}                        optional
    zones.png  8-bit grayscale, N*32+1 square, top row north, the legend number of every point; 0 is outside
    height.png 16-bit grayscale, same grid (optional; without it the ground gets the kinds' own hills)

Every piece's id comes from what and where it is, so a hand removal in plan.json keeps meaning the same piece.
A paved road that does not run along x or y is a free line: it is smoothed and laid in gently curving pieces
(curve.py). Through a town zone it becomes the main street. A town's own streets curve too.
"""
import json
import math
import os
import random
import struct
import zlib

import numpy as np

import border
import curve
import forest
import ruins
import greeble
import sidewalk
import suburb
import town
import windows
import yards
from esm import CELL, STEP, Esm, bases

KINDS = ("plain", "forest", "suburb", "town")
OUTSIDE = "plain"
BLEND_POINTS = 6        # zones fade into each other over twice this many points
HILLS = {"plain": 600, "forest": 600, "suburb": 150, "town": 100}
RUINS = {"plain": .1, "forest": .12}       # ruins per cell of zone, outside the built kinds
CLEARINGS = .12                             # further forest clearings per cell
PAVED_HALF = suburb.ROAD
ROWS = (4, 5)                   # pieces from street to street in a suburb: room for a house from each side
CROSS = (5, 9)                  # pieces from cross street to cross street
SHORTEST = 3                    # pieces in a street of its own
ROAD_Z = suburb.DECK
ROAD_MESH = "Landscape\\Roads\\Country\\RoadASkirtStr01.nif"
BEHIND = (4, 4)                 # pieces from a town's main street to the streets behind it: shops and a house back to back
SHOP_SETBACK = {"shop": 180, "diner": 420, "gas": 150}     # road edge to a front; poles and lamps stand at 90
ALLEY = (0, 0, 0, 40, 300)      # between two shops, mostly wall to wall
# Placed before the rest, nearest the middle first, so that every town has them, and only once.
NAMED = ("corner", "coffee", "general", "hardware", "inn")


def png(path):
    """A grayscale or palette PNG (8 or 16 bits, not interlaced) as rows of numbers, top row first."""
    data = open(path, "rb").read()
    at, body = 8, b""
    while at < len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        chunk = data[at + 8:at + 8 + size]
        if kind == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            body += chunk
        at += 12 + size
    if color not in (0, 3) or depth not in (8, 16) or interlace:
        raise SystemExit("%s must be a plain grayscale PNG of 8 or 16 bits" % path)
    step = depth // 8
    raw, stride = zlib.decompress(body), width * step
    out, above = bytearray(), bytearray(stride)
    for r in range(height):
        mode, row = raw[r * (stride + 1)], bytearray(raw[r * (stride + 1) + 1:(r + 1) * (stride + 1)])
        for i in range(stride):
            left = row[i - step] if i >= step else 0
            up, corner = above[i], above[i - step] if i >= step else 0
            if mode == 4:
                p = left + up - corner
                a, b, c = abs(p - left), abs(p - up), abs(p - corner)
                guess = left if a <= b and a <= c else up if b <= c else corner
            else:
                guess = (0, left, up, (left + up) // 2)[mode]
            row[i] = (row[i] + guess) & 255
        out += row
        above = row
    return np.frombuffer(bytes(out), ">u2" if depth == 16 else "u1").reshape(height, width).astype(int)


def blur(a, r):
    """Box blur of radius r, edges held."""
    for axis in (0, 1):
        pad = [(r + 1, r) if i == axis else (0, 0) for i in range(2)]
        total = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
        size = a.shape[axis]
        a = (np.take(total, range(2 * r + 1, 2 * r + 1 + size), axis) - np.take(total, range(size), axis)) / (2 * r + 1)
    return a


class Map:
    def __init__(self, folder):
        info = json.load(open(os.path.join(folder, "map.json")))
        self.info, self.seed = info, int(info.get("seed", 1))
        n = int(info["cells"])
        if not 1 <= n <= 11:
            raise SystemExit("cells must be 1 to 11")
        self.side = n * 32 + 1
        self.origin = [info["sw"][0] * CELL, info["sw"][1] * CELL]
        self.size = n * CELL
        self.box = (self.origin[0], self.origin[1], self.origin[0] + self.size, self.origin[1] + self.size)
        zones = png(os.path.join(folder, "zones.png"))[::-1]            # south row first from here on
        if zones.shape != (self.side, self.side):
            raise SystemExit("zones.png must be %d x %d" % (self.side, self.side))
        legend = {int(k): v for k, v in info["legend"].items()}
        legend[0] = {"kind": OUTSIDE, "density": 1.0}
        unknown = sorted(set(np.unique(zones)) - set(legend))
        if unknown:
            raise SystemExit("zones.png holds numbers the legend lacks: %s" % unknown)
        for entry in legend.values():
            if entry["kind"] not in KINDS:
                raise SystemExit("no generator for zone kind %r yet" % entry["kind"])
        self.weight, self.density = {}, {}
        self.raw = {}                           # each kind's own points, unblurred
        for kind in KINDS:
            mask = np.isin(zones, [k for k, v in legend.items() if v["kind"] == kind]).astype(float)
            dense = np.zeros(zones.shape)
            for k, v in legend.items():
                if v["kind"] == kind:
                    dense[zones == k] = float(v.get("density", 1.0))
            if mask.any():
                self.raw[kind] = mask > 0
                self.weight[kind] = blur(mask, BLEND_POINTS)
                self.density[kind] = blur(dense, BLEND_POINTS) / np.maximum(self.weight[kind], 1e-9)
        total = sum(self.weight.values())
        self.weight = {k: v / total for k, v in self.weight.items()}
        self.paved, self.dirt, free = [], [], []
        for road in info.get("roads", []):
            points = [tuple(map(float, p)) for p in road["points"]]
            if road["type"] == "paved":
                if all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 64 for a, b in zip(points, points[1:])):
                    self.paved += [self.square(a, b) for a, b in zip(points, points[1:])]
                else:
                    free.append(curve.smooth(points))
            else:
                self.dirt.append((points, float(road.get("width", 250)) / 2))
        self.main = []                          # a town's main street: shops, no houses
        off = [k for k, v in legend.items() if v.get("streets", True) is False]
        if "town" in self.weight:
            inside = (self.weight["town"] > .7) & ~np.isin(zones, off)
            drawn = [f for f in free if self.at(inside, *curve.along(f, sum(map(math.dist, f, f[1:])) / 2))]
            if drawn:                           # the first free road through the town is its main street
                free = [f for f in free if f is not drawn[0]]
                self.paved += self.lay_out(inside, drawn[0])
            else:
                self.paved += self.streets(inside, BEHIND, main=True)
        if "suburb" in self.weight:
            self.paved += self.streets((self.weight["suburb"] > .7) & ~np.isin(zones, off))
        self.network()
        self.spine = self.main_spine(drawn[0] if "town" in self.weight and drawn else None)
        self.lanes = []                         # other free roads, each a spine of its own
        for line in free:
            steps = max(1, round(sum(map(math.dist, line, line[1:])) / curve.PIECE))
            heading, turns = curve.follow(line, steps)
            self.lanes.append(curve.Spine(0, line[0], turns, hold=0, heading=heading))
        # The roads where they really run, in short straight bits.
        self.roads = []
        for a, b in self.paved:
            count = max(1, round(math.dist(a, b) / 256))
            points = [self.spine.place(a[0] + (b[0] - a[0]) * i / count, a[1] + (b[1] - a[1]) * i / count)[:2]
                      for i in range(count + 1)]
            self.roads += [(p, q, (a, b) in self.main) for p, q in zip(points, points[1:])]
        for lane in self.lanes:
            x, y = lane.start
            points = [lane.place(x + 256 * i, y)[:2] for i in range(4 * len(lane.turns) + 1)]
            self.roads += [(p, q, False) for p, q in zip(points, points[1:])]

    def lay_out(self, inside, line):
        """A town's streets around a drawn main street: the grid is laid out straight, as long as the drawn line, and
        main_spine() then carries it along the line."""
        rows, cols = np.nonzero(inside)
        along = 0 if np.ptp(cols) >= np.ptp(rows) else 1
        if (line[-1][along] - line[0][along]) < 0:
            line.reverse()
        steps = max(3, round(sum(map(math.dist, line, line[1:])) / curve.PIECE))
        at = self.origin[1 - along] + round((line[0][1 - along] - self.origin[1 - along]) / 128) * 128
        # On the cross streets' own steps, or they would run over the main street with no junction.
        low = self.origin[along] + round((line[0][along] - self.origin[along]) / curve.PIECE) * curve.PIECE
        ends = [(low + k * curve.PIECE, at) for k in (0, steps)]
        a, b = [tuple(map(float, p if along == 0 else (p[1], p[0]))) for p in ends]
        self.paved.append((a, b))
        return [(a, b)] + [s for s in self.streets(inside, BEHIND, main=True) if s != (a, b)]

    def main_spine(self, line):
        """The curve a town's grid follows: the drawn main street's, else a gentle S from the seed. Straight wherever a
        junction or corner piece stands, or at a street's end."""
        if not self.main:
            return curve.Straight()
        along = 0 if abs(self.main[0][1][0] - self.main[0][0][0]) > abs(self.main[0][1][1] - self.main[0][0][1]) else 1
        low = min(p[along] for segment in self.paved for p in segment)
        high = max(p[along] for segment in self.paved for p in segment)
        level = self.main[0][0][1 - along]
        start = (low, level) if along == 0 else (level, low)
        steps = max(1, round((high - low) / curve.PIECE))
        nodes = {round((node[along] - low) / curve.PIECE) for node in self.joints}
        straight = {i for n in nodes for i in (n - 1, n)}
        if line is not None:
            first = round((min(p[along] for segment in self.main for p in segment) - low) / curve.PIECE)
            lead = curve.along(line, 0)
            # No sharper than the automatic streets: the streets inside the curve would run out of length.
            heading, turns = curve.follow(line, steps - first, {i - first for i in straight}, curve.STEP)
            spine = curve.Spine(along, start, [0.0] * first + turns, hold=first, heading=heading)
            spine.points = [(x + lead[0] - spine.points[first][0], y + lead[1] - spine.points[first][1])
                            for x, y in spine.points]
            return spine
        rng = random.Random(self.seed + 31)
        way = rng.choice((1, -1))
        turns, swing, curved = [], 0.0, False
        for i in range(steps):
            if i in straight:
                if curved:              # the next run bends the other way
                    way, curved = -way, False
                turns.append(0.0)
                continue
            turn = way * curve.STEP
            if abs(swing + turn) > 4 * curve.STEP:
                turn = 0.0
            turns.append(turn)
            swing, curved = swing + turn, curved or bool(turn)
        return curve.Spine(along, start, turns)

    def network(self):
        """The paved roads as pieces between points a piece apart: the pieces, the ways out of every point, the
        points that need a junction or corner piece, and the corners' arcs."""
        self.pieces = set()
        for a, b in self.paved:
            count = round(math.dist(a, b) / suburb.SEGMENT)
            if not count:
                continue
            step = ((b[0] - a[0]) / count, (b[1] - a[1]) / count)
            for i in range(count):
                ends = [(round(a[0] + step[0] * k), round(a[1] + step[1] * k)) for k in (i, i + 1)]
                self.pieces.add(tuple(sorted(ends)))
        self.ways = {}
        for p, q in self.pieces:
            u = ((q[0] > p[0]) - (q[0] < p[0]), (q[1] > p[1]) - (q[1] < p[1]))
            self.ways.setdefault(p, set()).add(u)
            self.ways.setdefault(q, set()).add((-u[0], -u[1]))
        self.joints, self.bends = {}, []
        for node, ways in self.ways.items():
            if len(ways) > 2:
                self.joints[node] = ways
            elif len(ways) == 2 and sum(w[0] for w in ways) and sum(w[1] for w in ways):
                self.joints[node] = ways
                a, b = sorted(ways)
                r = suburb.BEND
                centre = (node[0] + r * (a[0] + b[0]), node[1] + r * (a[1] + b[1]))
                self.bends.append([(centre[0] - r * (b[0] * math.cos(t) + a[0] * math.sin(t)),
                                    centre[1] - r * (b[1] * math.cos(t) + a[1] * math.sin(t)))
                                   for t in np.linspace(0, math.pi / 2, 7)])

    def streets(self, inside, rows_apart=ROWS, main=False):
        """Paved streets through built zones: parallel ones along the zones' longer side, joined by cross
        streets. A drawn paved road that runs the same way sets where they fall; drawn roads are not doubled.
        With `main`, the one they are laid out from is kept in self.main."""
        if not inside.any():
            return []
        rows, cols = np.nonzero(inside)
        along = 0 if np.ptp(cols) >= np.ptp(rows) else 1            # 0: streets run east-west
        every = suburb.SEGMENT // STEP
        low = [self.origin[0] + STEP * cols.min(), self.origin[1] + STEP * rows.min()]
        high = [self.origin[0] + STEP * cols.max(), self.origin[1] + STEP * rows.max()]
        drawn = [(a, b) for a, b in self.paved if abs(b[along] - a[along]) > abs(b[1 - along] - a[1 - along])]

        rng = random.Random(self.seed + 23)

        def lines(axis, gaps, anchor):
            """Positions across `axis` of lines in the zones' box, unevenly spaced, through `anchor`."""
            out = [anchor]
            for way, end in ((1, high[1 - axis]), (-1, low[1 - axis])):
                at = anchor
                while (end - at) * way > 0:
                    at += way * suburb.SEGMENT * rng.randint(*gaps)
                    out.append(at)
            return sorted(at for at in out if low[1 - axis] <= at <= high[1 - axis])

        def runs(axis, at):
            """(start, end) stretches of a line that lie in the zones, on the road pieces' steps."""
            stops = np.arange(0, self.side, every)
            where = self.origin[axis] + STEP * stops
            points = [where, np.full(len(stops), at)]
            ok = self.at(inside, points[axis], points[1 - axis]) & (self.origin[1 - axis] <= at <= self.box[3 - axis])
            out, start = [], None
            for t, yes in zip(list(where) + [None], list(ok) + [False]):
                if yes:
                    start = t if start is None else start
                    last = t
                elif start is not None:
                    out.append((float(start), float(last)))
                    start = None
            return out

        def segment(axis, at, a, b):
            return tuple((t, float(at)) if axis == 0 else (float(at), t) for t in (a, b))

        def middle(axis):
            half = self.origin[axis] + round((low[axis] + high[axis] - 2 * self.origin[axis]) / 2 / suburb.SEGMENT) * suburb.SEGMENT
            return half

        anchor = drawn[0][0][1 - along] if drawn else middle(1 - along)
        out = []
        for at in lines(along, rows_apart, anchor):
            if any(abs(a[1 - along] - at) < rows_apart[0] * suburb.SEGMENT - 1 for a, _ in drawn):
                continue
            out += [segment(along, at, a, b) for a, b in runs(along, at) if b - a >= SHORTEST * suburb.SEGMENT]
        joined = out + drawn
        if main:
            self.main = [(a, b) for a, b in joined if a[1 - along] == anchor]
        across = 1 - along
        # Cross streets are placed block by block, so they do not line up into a grid. A town's cross its main street,
        # which leaves it longer stretches between junctions to curve in.
        shared = lines(across, (6, 9), middle(along) + suburb.SEGMENT * rng.randint(-3, 3)) if main else None
        levels = sorted({p[across] for p, _ in joined})
        for near, far in zip(levels, levels[1:]):
            for at in shared or lines(across, CROSS, middle(along) + suburb.SEGMENT * rng.randint(-3, 3)):
                meets = {p[across] for p, q in joined
                         if p[across] in (near, far) and min(p[along], q[along]) <= at <= max(p[along], q[along])}
                whole = any(a <= near and far <= b for a, b in runs(across, at))
                if len(meets) == 2 and whole:           # from one street to the next: no dead stubs
                    out.append(segment(across, at, near, far))
        return out

    def square(self, a, b):
        """A paved segment along an axis, a whole number of road pieces long."""
        along = 0 if abs(b[0] - a[0]) >= abs(b[1] - a[1]) else 1
        length = round((b[along] - a[along]) / suburb.SEGMENT) * suburb.SEGMENT
        end = list(a)
        end[along] += length
        if math.dist(end, b) > 8:
            print("paved road moved to the grid: %s -> %s ends at %s" % (a, b, tuple(end)))
        return a, tuple(end)

    def at(self, grid, x, y):
        i = np.clip(((np.asarray(x) - self.origin[0]) / STEP).round().astype(int), 0, self.side - 1)
        j = np.clip(((np.asarray(y) - self.origin[1]) / STEP).round().astype(int), 0, self.side - 1)
        return grid[j, i]

    def has(self, x, y):
        x0, y0, x1, y1 = self.box
        return (x0 <= x) & (x < x1) & (y0 <= y) & (y < y1)

    def road_distance(self, xs, ys):
        """Distance of each point outside the nearest road's edge (below 0 on a road)."""
        best = np.full(np.asarray(xs).shape, 1e9)
        for a, b, _ in self.roads:
            best = np.minimum(best, forest.from_trails(xs, ys, [[a, b]]) - PAVED_HALF)
        for arc in self.bends:
            best = np.minimum(best, forest.from_trails(xs, ys, [arc]) - PAVED_HALF)
        for points, half in self.dirt:
            best = np.minimum(best, forest.from_trails(xs, ys, [points]) - half)
        return best


def footprint(group, x, y, turn, step=200):
    """Points over a group's turned footprint."""
    hw, hh = group["half"]
    out = []
    for u in np.linspace(-hw, hw, max(3, int(2 * hw // step) + 1)):
        for v in np.linspace(-hh, hh, max(3, int(2 * hh // step) + 1)):
            dx, dy = ruins.turned(u, v, turn)
            out.append((x + dx, y + dy))
    return np.array(out)


def fits(m, spot, spots, kind, share, road_gap):
    group, x, y, turn = spot
    points = footprint(*spot)
    xs, ys = points[:, 0], points[:, 1]
    if not m.has(xs, ys).all() or (m.at(m.weight[kind], xs, ys) > .5).mean() < share:
        return False
    if m.road_distance(xs, ys).min() < road_gap:
        return False
    for other, ox, oy, oturn in spots:
        theirs = footprint(other, ox, oy, oturn)
        if (ruins.inside(xs, ys, other, ox, oy, oturn) < 150).any() or (
                ruins.inside(theirs[:, 0], theirs[:, 1], group, x, y, turn) < 150).any():
            return False
    return True


def shops(m, designs):
    """(group, x, y, turn) of a town's main street: the gas station at one end, the diner at the other, and between
    them shops wall to wall on both sides, filled from the middle outwards."""
    if not m.main:
        return []
    rng = random.Random(m.seed + 41)
    along = 0 if abs(m.main[0][1][0] - m.main[0][0][0]) > abs(m.main[0][1][1] - m.main[0][0][1]) else 1
    ends = [p[along] for segment in m.main for p in segment]
    low, high = min(ends), max(ends)
    middle, level = (low + high) / 2, m.main[0][0][1 - along]
    spots = []

    def stand(group, t, side):
        """The spot of a group whose middle is `t` along the street, on one side of it."""
        n = (0, side) if along == 0 else (side, 0)
        want = math.atan2(-n[0], -n[1])
        turn = (want - group["front"]) % (2 * math.pi)
        ex, ey = ruins.turned(1, 0, turn), ruins.turned(0, 1, turn)
        hw, hh = group["half"]
        wide = hw * abs(ex[along]) + hh * abs(ey[along])
        deep = hw * abs(ex[1 - along]) + hh * abs(ey[1 - along])
        off = PAVED_HALF + SHOP_SETBACK[group["kind"]] + deep
        at = [0.0, 0.0]
        at[along], at[1 - along] = t, level + side * off
        x, y, swung = m.spine.place(*at)
        return (group, x, y, turn - swung), wide

    def clear(spot, share=.8):
        points = footprint(*spot)
        xs, ys = points[:, 0], points[:, 1]
        if not m.has(xs, ys).all() or (m.at(m.weight["town"], xs, ys) > .5).mean() < share:
            return False
        if m.road_distance(xs, ys).min() < 100:
            return False
        for other in spots:
            theirs = footprint(*other)
            if (ruins.inside(xs, ys, *other) <= 0).sum() > 2 or (ruins.inside(theirs[:, 0], theirs[:, 1], *spot) <= 0).sum() > 2:
                return False
        return True

    for name, end, way, side in (("gas", high, -1, 1), ("diner", low, 1, -1)):
        for step in range(0, int(high - low), 256):
            _, wide = stand(designs[name], 0, side)
            spot, _ = stand(designs[name], end + way * (wide + step), side)
            if clear(spot, .6):
                spots.append(spot)
                break
        else:
            print("no room on the main street for the", name)

    named = [n for n in NAMED if n in designs]
    others = sorted(n for n, g in designs.items() if g["kind"] == "shop" and n not in named)
    others = rng.sample(others, len(others))
    order = rng.sample(named, len(named)) + others
    # The small cottages count as used once already, or they would be half the street.
    used = {name: int(name.startswith("cottage")) for name in order}
    # Four rows grow from the middle: each side of the street, each direction.
    rows = [(side, way, [middle + way * 20, None]) for side in (1, -1) for way in (1, -1)]
    live = rows[:]
    while live:
        row = min(live, key=lambda r: abs(r[2][0] - middle))
        side, way, t = row
        # No two of a sort side by side.
        # A town has one of each place with a name.
        for name in sorted((n for n in order if not (n in NAMED and used[n])),
                           key=lambda n: (n.split("_")[0] == t[1], used[n])):
            _, wide = stand(designs[name], 0, side)
            spot, _ = stand(designs[name], t[0] + way * wide, side)
            if low <= t[0] + way * 2 * wide <= high and clear(spot):
                spots.append(spot)
                used[name] += 1
                t[1] = name.split("_")[0]
                t[0] += way * (2 * wide + rng.choice(ALLEY))
                break
        else:
            t[0] += way * 128
            if not low <= t[0] <= high:
                live.remove(row)
    return spots


def lots(m, groups, kind="suburb", taken=()):
    """Houses along the roads through a built kind's zones, walls square to their road, each facing it. A town's
    main street is left to its shops; `taken` are the spots already built on."""
    if kind not in m.weight:
        return []
    rng = random.Random(m.seed + 17)
    homes = [g for g in groups if suburb.house(g)]
    order = rng.sample(homes, len(homes))
    segments = [(a, b, PAVED_HALF) for a, b in m.paved if (a, b) not in m.main]
    flat = len(segments)                        # those follow the town's curve
    segments += [(a, b, half) for points, half in m.dirt for a, b in zip(points, points[1:])]
    spots, used = [], [0] * len(order)
    quarter = math.pi / 2
    for number_of, (a, b, half) in enumerate(segments):
        length = math.dist(a, b)
        if length < 1:
            continue
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        for side in (1, -1):
            n = (-u[1] * side, u[0] * side)             # from the road towards the house
            want = math.atan2(-n[0], -n[1])             # the heading from the house back to the road
            t = rng.uniform(0, 800)
            while t < length:
                jitter = rng.uniform(0, 300)            # not all on one line
                # The least used house that fits here, so a big one does not leave the rest of the street empty.
                for number in sorted(range(len(order)), key=used.__getitem__):
                    group = order[number]
                    front = suburb.front(group)
                    k = round((group["axis"] - front) / quarter) if front is not None else rng.randrange(4)
                    turn = (want - group["axis"] + k * quarter) % (2 * math.pi)
                    ex, ey = ruins.turned(1, 0, turn), ruins.turned(0, 1, turn)
                    hw, hh = group["half"]
                    wide = hw * abs(ex[0] * u[0] + ex[1] * u[1]) + hh * abs(ey[0] * u[0] + ey[1] * u[1])
                    deep = hw * abs(ex[0] * n[0] + ex[1] * n[1]) + hh * abs(ey[0] * n[0] + ey[1] * n[1])
                    off = half + suburb.SETBACK + deep + jitter
                    at = (a[0] + u[0] * (t + wide) + n[0] * off, a[1] + u[1] * (t + wide) + n[1] * off)
                    x, y, swung = m.spine.place(*at) if number_of < flat else (*at, 0.0)
                    spot = (group, x, y, turn - swung)
                    if t + 2 * wide <= length + 400 and fits(m, spot, list(taken) + spots, kind, .85, 100):
                        spots.append(spot)
                        used[number] += 1
                        t += 2 * wide + rng.uniform(150, 600)
                        break
                else:
                    t += 256
    return spots


def scattered(m, groups, taken):
    """Lone ruins in plain and forest zones, as many as their area asks for."""
    rng = random.Random(m.seed + 7)
    out, used = [], 0
    for kind, rate in RUINS.items():
        if kind not in m.weight:
            continue
        solid = np.argwhere(m.weight[kind] > .9)
        wanted = round(rate * len(solid) / 1024)
        order = rng.sample([g for g in groups if not g["skip"]], sum(not g["skip"] for g in groups))
        if kind == "forest":
            order.sort(key=lambda g: sum(k.startswith("shacks\\") for k in g["kinds"]) <= len(g["kinds"]) / 2)
        placed = 0
        for _ in range(wanted * 200):
            if placed == wanted:
                break
            j, i = solid[rng.randrange(len(solid))]
            group = order[used % len(order)]
            spot = (group, m.origin[0] + STEP * i, m.origin[1] + STEP * j, rng.uniform(0, 2 * math.pi))
            # Well away from roads and other houses, so their level pads do not tilt each other.
            if fits(m, spot, taken + out, kind, .9, 1200):
                out.append(spot)
                used += 1
                placed += 1
    return out


def heights(m, hill, folder, spots_built, spots_wild, paved=()):
    """Near heights (south row first) and the level of the paved ground."""
    xs, ys = np.meshgrid(m.origin[0] + STEP * np.arange(m.side), m.origin[1] + STEP * np.arange(m.side))
    picture = os.path.join(folder, "height.png")
    if os.path.exists(picture):
        low, high = m.info["height"]["min"], m.info["height"]["max"]
        v = png(picture)[::-1]
        if v.shape != xs.shape or v.max() < 256:
            raise SystemExit("height.png must be 16-bit, %d x %d" % (m.side, m.side))
        h = low + v / 65535 * (high - low)
    else:
        rise = sum(w * HILLS[k] for k, w in m.weight.items())
        h = hill(xs, ys, 1.0, m.seed) * rise
    # One level under all paved roads and the lots beside roads: the road pieces are flat.
    away = np.full(xs.shape, 1e9)
    for a, b, _ in m.roads:
        away = np.minimum(away, forest.from_trails(xs, ys, [[a, b]]) - PAVED_HALF - 200)
    for group, x, y, turn in list(spots_built) + list(paved):
        away = np.minimum(away, ruins.inside(xs, ys, group, x, y, turn))
    flat = away <= 0
    level = float(np.median(h[flat])) if flat.any() else 0.0
    t = np.clip(away / ruins.BLEND, 0, 1)
    h = level + (h - level) * (t * t * (3 - 2 * t))
    # A bent road piece has no collision: the ground comes up under it to just below its surface.
    bent = np.full(xs.shape, 1e9)
    for a, b in bends_of(m):
        bent = np.minimum(bent, forest.from_trails(xs, ys, [[a, b]]))
    h = np.round((h + np.where(bent <= 250, 8, 0)) / 8) * 8
    pads = [level] * len(spots_built) + ruins.level(h, m.origin, spots_wild)
    return h.astype("<i2"), level, pads


def bends_of(m):
    """The stretches of road that curve."""
    out = []
    for a, b in m.paved:
        count = max(1, round(math.dist(a, b) / 256))
        for i in range(count):
            p, q = [(a[0] + (b[0] - a[0]) * k / count, a[1] + (b[1] - a[1]) * k / count) for k in (i, i + 1)]
            if m.spine.bend((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 256)[0]:
                out.append((m.spine.place(*p)[:2], m.spine.place(*q)[:2]))
    for lane in m.lanes:
        x, y = lane.start
        for i in range(4 * len(lane.turns)):
            if lane.turns[i // 4]:
                out.append((lane.place(x + 256 * i, y)[:2], lane.place(x + 256 * (i + 1), y)[:2]))
    return out


def road_refs(m, forms, level, bent):
    """Paved road pieces (junctions and corners where roads meet, ends where one stops), and poles, lamps and wrecks
    beside and on them."""
    rng = random.Random(m.seed + 19)
    out = {}

    def put(name, x, y, z, heading, spine=None):
        # Placed on the flat grid, then carried to where the road runs.
        spine = spine or m.spine
        piece = name in suburb.PIECES or name == suburb.SHORT
        length = suburb.SEGMENT if name in suburb.PIECES else suburb.SEGMENT / 2
        axis = math.pi / 2 if getattr(spine, "axis", 0) else 0.0
        along = abs(math.sin(heading - axis)) < .5      # not a cross street
        angle, ground_length = spine.bend(x, y, length) if piece and along else (0.0, length)
        x, y, swung = spine.place(x, y)
        heading -= swung
        base = forms[name]
        if angle:
            base = bent(angle, ground_length)
            heading = -(axis + swung)                                   # its own x runs the way the spine does
        ident = "s:%s:%d_%d" % (name, round(x), round(y))
        out[ident] = {"id": ident, "base": base, "pos": [round(x, 1), round(y, 1), round(z, 1)],
                      "rot": [0.0, 0.0, round(heading % (2 * math.pi), 4)], "scale": 1.0, "source": "street"}

    def meets(point, skip):
        return any(n != skip and forest.from_trails(*point, [[a, b]]) < 400 for n, (a, b) in enumerate(m.paved))

    def near_joint(point, reach):
        return any(math.dist(point, node) < reach for node in m.joints)

    z = level + ROAD_Z
    # A junction or corner piece lies a unit under the roads that run onto it.
    for (x, y), ways in sorted(m.joints.items()):
        if len(ways) == 4:
            put(suburb.CROSSING, x, y, z - 1, 0.0)
        elif len(ways) == 3:        # its side road leaves toward its own +y
            sx, sy = sum(w[0] for w in ways), sum(w[1] for w in ways)     # the two through ways cancel
            put(suburb.TEE, x, y, z - 1, math.atan2(sx, sy))
        else:                       # its two ways out are its own -x and +y
            for quarter in range(4):
                h = quarter * math.pi / 2
                if {tuple(round(v) for v in ruins.turned(*w, h)) for w in ((-1, 0), (0, 1))} == ways:
                    dx, dy = ruins.turned(*suburb.BEND_CORNER, h)
                    put(suburb.BEND_PIECE, x - dx, y - dy, z - 1, h)
    for p, q in sorted(m.pieces):
        along_y = p[0] == q[0]
        heading = math.pi / 2 if along_y else 0.0
        lift = z + (1 if along_y else 0)
        middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        joined = [n for n in (p, q) if n in m.joints]
        if not joined:
            put(rng.choice(suburb.PIECES), *middle, lift, heading)
        elif len(joined) == 2:
            put(suburb.SHORT, *middle, lift, heading)
        else:                       # a half piece at the far end: the junction covers the rest
            away = q if joined[0] == p else p
            put(suburb.SHORT, middle[0] + (away[0] - middle[0]) / 2, middle[1] + (away[1] - middle[1]) / 2, lift, heading)
    for node, ways in sorted(m.ways.items()):
        if len(ways) == 1:
            (ux, uy), = ways
            if sum(forest.from_trails(*node, [[a, b]]) < 400 for a, b in m.paved) == 1:
                put(suburb.ENDS[1], *node, z + (1 if uy else 0), math.atan2(uy, -ux))     # its cap points out

    for number, (a, b) in enumerate(m.paved):
        length = math.dist(a, b)
        if not length:
            continue
        heading = 0.0 if a[1] == b[1] else math.pi / 2
        d = ruins.turned(1, 0, heading)                 # the pieces' own +x in the world
        a, b = sorted((a, b), key=lambda p: p[0] * d[0] + p[1] * d[1])
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        at = lambda t, side=0.0: (a[0] + u[0] * t - u[1] * side, a[1] + u[1] * t + u[0] * side)
        lift = z + (1 if heading else 0)
        for name, first, gap, side in ((suburb.POLE, 300, 1536, PAVED_HALF + 90), (suburb.LAMP, 1100, 2560, -PAVED_HALF - 90)):
            t = first
            while t < length:
                if not meets(at(t, side), number) and not near_joint(at(t, side), 720):
                    # the lamp's arm reaches toward its own -y: turn it over the road
                    put(name, *at(t, side), level, heading + (math.pi if name == suburb.LAMP else 0.0))
                t += gap
        t = rng.uniform(900, 1800)
        while t < length - 400:
            lane = rng.choice((-1, 1))
            name, off = rng.choice(suburb.CARS), rng.uniform(150, 260)
            x, y, _ = m.spine.place(*at(t))
            if "town" in m.weight and m.at(m.weight["town"], x, y) > .5:
                off = min(off, 160)                     # clear of the curbs
            car = (name, at(t, lane * off), heading + (0.0 if lane < 0 else math.pi) + rng.gauss(0, .15))
            if not near_joint(car[1], 800):
                put(car[0], *car[1], lift, car[2])
            t += rng.uniform(1200, 2800)
    for lane in m.lanes:
        x, y = lane.start
        for i in range(len(lane.turns)):
            put(rng.choice(suburb.PIECES), x + suburb.SEGMENT * (i + .5), y, z, 0.0, lane)
        put(suburb.ENDS[0], x, y, z, 0.0, lane)
        put(suburb.ENDS[1], x + suburb.SEGMENT * len(lane.turns), y, z, 0.0, lane)
    return list(out.values())


def main(a, g):
    """`a` is plain.py's arguments, `g` the plain.py module with its rules and helpers."""
    folder = a.map
    m = Map(folder)
    os.makedirs(a.site, exist_ok=True)
    save = lambda name, value: json.dump(value, open(os.path.join(a.site, name), "w"), indent=1)
    esm = Esm(a.esm)
    every = bases(esm)
    by_name = {v["edid"]: "%08X" % form for form, v in every.items()}

    groups = ruins.library(esm, every, suburb.FLATNESS)
    stores = shops(m, town.library(esm, every)) if m.main else []
    built = lots(m, groups, "suburb", stores)
    built += lots(m, groups, "town", stores + built)
    wild = scattered(m, groups, stores + built)
    spots = stores + built + wild
    walks = sidewalk.lay(m, stores)
    paved = sidewalk.spots(walks["pads"])
    save("houses.json", [{"group": "%08X" % group["refs"][0][0], "pos": [round(float(x)), round(float(y))],
                          "turn": round(turn, 3), "half": [round(v) for v in group["half"]]}
                         for group, x, y, turn in built])
    save("shops.json", [{"name": group["name"], "kind": group["kind"], "pos": [round(float(x)), round(float(y))], "turn": round(turn, 3),
                         "half": [round(v) for v in group["half"]]} for group, x, y, turn in stores])
    near, level, pads = heights(m, g.hill, folder, stores + built, wild, paved)
    hand = os.path.join(a.site, "terrain_hand.bin")        # sculpted in the editor; only read
    if os.path.exists(hand):
        near = np.fromfile(hand, "<i2").reshape(m.side, m.side)
        print("WARNING: terrain_hand.bin in the site folder overrides the painted and generated heights")
        level = float(near[0, 0]) if not m.paved else float(m.at(near, *m.paved[0][0]))
        pads = [float(m.at(near, x, y)) for _, x, y, _ in spots]

    # Far terrain: the map's own heights inside it, running out into hills.
    far = 2 * g.FAR * 8 + 1
    far_origin = [(m.origin[0] + m.size // 2) // CELL * CELL - g.FAR * CELL,
                  (m.origin[1] + m.size // 2) // CELL * CELL - g.FAR * CELL]
    xs, ys = np.meshgrid(far_origin[0] + 512 * np.arange(far), far_origin[1] + 512 * np.arange(far))
    edge = m.at(near, xs, ys).astype(float)
    out = np.hypot(xs - np.clip(xs, m.box[0], m.box[2]), ys - np.clip(ys, m.box[1], m.box[3]))
    far_h = np.round(edge + (g.hill(xs, ys, HILLS[OUTSIDE], m.seed) - edge) * np.clip(out / 8000, 0, 1)).astype("<i2")
    near.tofile(os.path.join(a.site, "terrain_near.bin"))
    far_h.tofile(os.path.join(a.site, "terrain_far.bin"))
    save("terrain.json", {"near": {"origin": m.origin, "step": STEP, "cols": m.side, "rows": m.side},
                          "far": {"origin": far_origin, "step": 512, "cols": far, "rows": far}})

    def ground(x, y):
        gx, gy = (x - m.origin[0]) / STEP, (y - m.origin[1]) / STEP
        i, j = min(int(gx), m.side - 2), min(int(gy), m.side - 2)
        fx, fy = gx - i, gy - j
        return float((near[j, i] * (1 - fx) + near[j, i + 1] * fx) * (1 - fy)
                     + (near[j + 1, i] * (1 - fx) + near[j + 1, i + 1] * fx) * fy)

    # Each kind's rules run over the whole map and are then cut to its zones, so repainting leaves the rest be.
    thin = lambda rules, f: [(r[0], r[1], r[2] * f, *r[3:]) for r in rules]
    rules = {"plain": (g.PLANTS, g.TALL), "forest": (forest.PLANTS, forest.TALL),
             "suburb": (thin(g.PLANTS, .6), thin(g.TALL, .4)),
             "town": (thin(g.PLANTS, .5), thin(g.TALL, .2))}
    clear_rng = random.Random(m.seed + 11)
    clearings = []
    if "forest" in m.weight:
        solid = np.argwhere(m.weight["forest"] > .9)
        for _ in range(round(CLEARINGS * len(solid) / 1024)):
            j, i = solid[clear_rng.randrange(len(solid))]
            clearings.append((m.origin[0] + STEP * i, m.origin[1] + STEP * j, forest.CLEAR))
    edge = border.Edge(m, g.noise)
    refs = {}
    for number, kind in enumerate(KINDS):
        if kind not in m.weight:
            continue
        most = max(1.0, float(m.density[kind][m.weight[kind] > .5].max(initial=1.0)))
        for tall, ruleset in enumerate(rules[kind]):
            for rule in ruleset:
                # One stream per kind and rule, so a change to one rule moves nothing else.
                seed = zlib.crc32(("%d %s %s" % (m.seed, kind, rule[0])).encode())
                found = g.scatter(seed, by_name, thin([rule], most), box=m.box)
                if not found:
                    continue
                x, y = np.array([r["pos"][0] for r in found]), np.array([r["pos"][1] for r in found])
                chance = m.at(m.weight[kind], x, y) * m.at(m.density[kind], x, y) / most
                if kind in ("plain", "forest"):
                    chance = chance * edge.factor(rule[0], x, y)
                luck = np.array([zlib.crc32(("%s %d %d" % (rule[0], round(px), round(py))).encode()) / 2 ** 32
                                 for px, py in zip(x, y)])
                keep = luck < chance
                wide = bool(tall) or rule[0] == "undergrowth"
                away = m.road_distance(x, y)
                keep &= away > (220 if wide else 20)
                if wide:
                    for cx, cy, radius in clearings:
                        keep &= np.hypot(x - cx, y - cy) > radius
                if rule[0] != "tufts":
                    for group, sx, sy, turn in spots:
                        keep &= ruins.inside(x, y, group, sx, sy, turn) > 100
                for group, sx, sy, turn in paved:       # nothing grows through the paving
                    keep &= ruins.inside(x, y, group, sx, sy, turn) > (60 if wide else 16)
                for r, wanted in zip(found, keep):
                    if not wanted:
                        continue
                    name = every[int(r["base"], 16)]["edid"]
                    r["id"] = "g:%s:%s:%d_%d" % (kind, name, round(r["pos"][0]), round(r["pos"][1]))
                    r["pos"][2] = round(ground(*r["pos"][:2]) - 4, 1)
                    if name.startswith(("Bramble", "DeadShrub")):
                        r["swap"] = "IronManPlainBrown"
                    if forest.is_tree(name) or name.startswith("TreeBlasted0"):      # smaller toward the houses
                        r["scale"] = round(r["scale"] * float(edge.size(*r["pos"][:2])), 2)
                    refs[r["id"]] = r
    if "forest" in m.weight:
        trees = [r for i, r in refs.items() if i.startswith("g:forest:") and forest.is_tree(i.split(":")[2])]
        ring = forest.rings(trees, by_name)
        if ring:
            x, y = np.array([r["pos"][0] for r in ring]), np.array([r["pos"][1] for r in ring])
            keep = m.road_distance(x, y) > 20
            for cx, cy, radius in clearings:
                keep &= np.hypot(x - cx, y - cy) > radius
            for group, sx, sy, turn in spots:
                keep &= ruins.inside(x, y, group, sx, sy, turn) > 100
            for r, wanted in zip(ring, keep):
                if not wanted:
                    continue
                r["pos"][2] = round(ground(*r["pos"][:2]) - 4 + r.pop("lift"), 1)
                if every[int(r["base"], 16)]["edid"].startswith("DeadShrub"):
                    r["swap"] = "IronManPlainBrown"
                refs[r["id"]] = r
    yard, areas, lawns = yards.place(m, built, every, by_name, ground, PAVED_HALF, stores)
    for r in edge.fringe(g.scatter, by_name, every, ground, m.road_distance, spots, paved, lawns):
        refs[r["id"]] = r

    # Scattered growth, logs and rubble give way to fences, paths, sheds and what stands in the yards.
    for ident, r in list(refs.items()):
        x, y = r["pos"][:2]
        if any(a[0] - 40 < x < a[2] + 40 and a[1] - 40 < y < a[3] + 40 for a in areas):
            del refs[ident]
    refs = list(refs.values()) + yard
    for spot, pad in zip(spots, pads):
        for r in ruins.placed([spot], [pad]):
            r["id"] += ".%d_%d" % (round(spot[1]), round(spot[2]))
            refs.append(r)
    new_statics = {}
    if m.roads:
        straight = g.vanilla(a.meshes, [ROAD_MESH], "meshes")[ROAD_MESH]

        def bent(angle, length):
            name = curve.name(angle, length)
            if name not in new_statics:
                mesh, bounds = curve.bend_nif(straight, angle, round(length))
                path = os.path.join(a.site, "files", "Meshes", "IronManRoads", name + ".nif")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(mesh)
                new_statics[name] = {"edid": name, "type": "STAT", "model": "IronManRoads\\" + name + ".nif",
                                     "bounds": bounds, "new": True}
            return name

        refs += road_refs(m, by_name, level, bent)
    for name, x, y, lift, turn in walks["refs"]:
        ident = "w:%s:%d_%d" % (name, round(x), round(y))
        refs.append({"id": ident, "base": by_name[name], "pos": [round(x, 1), round(y, 1), round(level + lift, 1)],
                     "rot": [0.0, 0.0, round(turn % (2 * math.pi), 4)], "scale": 1.0, "source": "street"})
    added, dropped, count = edge.line(by_name, every, ground, m.road_distance, spots, paved, lawns, refs)
    dropped = set(dropped)
    refs = [r for r in refs if r["id"] not in dropped] + added
    print("edge line:", ", ".join("%d %s" % (n, what) for what, n in count.items()), "|", len(dropped),
          "bits of growth cleared")
    if stores:          # the shops' clutter, once everything it has to keep clear of stands
        added, dropped, rejected, count = greeble.furnish(
            every, stores, pads[:len(stores)], refs, m.road_distance, paved, ground, a.meshes, m.seed)
        dropped = set(dropped)
        refs = [r for r in refs if r["id"] not in dropped] + added
        print("shop clutter:", count, "pieces placed",
              "|", sum(rejected.values()), "placements rejected:",
              ", ".join("%d %s" % (n, why) for why, n in rejected.most_common()), "|", len(dropped),
              "bits of brush cleared")

    g.GRASS["IronManForestFloor"], g.OWN_LOOK["IronManForestFloor"] = forest.FLOOR, forest.FLOOR_LIKE
    g.add_forest_grass(g.GRASS, g.OWN_LOOK)
    textures = g.grass_textures(esm, a, g.GRASS, g.OWN_LOOK)
    for r in refs:          # the forest's tufts only; the plain keeps its own look
        if r["base"] not in new_statics and r["id"].startswith("g:forest:DriedGrassCluster") or (
                r["id"].startswith("g:forest:") and every[int(r["base"], 16)]["edid"].startswith("DriedGrassCluster")):
            r["swap"] = "IronManForestDry"
    copies = [[old, "IronManPlain\\" + old.split("\\")[-1]] for old in g.BROWN]
    for old, data in g.vanilla(a.materials, g.BROWN).items():
        path = os.path.join(a.site, "files", "Materials", "IronManPlain", old.split("\\")[-1])
        with open(path, "wb") as f:
            f.write(data)
    used = sorted({r["base"] for r in refs})
    ours = {every[int(k, 16)]["edid"] for k in used if k not in new_statics} & set(windows.KINDS)
    if ours:
        import glob
        archives = sorted(glob.glob(os.path.join(glob.escape(a.textures), "*Textures*.ba2")))
        windows.write(a.site, sorted(ours), g.vanilla(a.meshes, [windows.SOURCE], "meshes")[windows.SOURCE],
                      g.vanilla(a.materials, [windows.MATERIAL])[windows.MATERIAL],
                      [g.texture(archives, n) for n in windows.SHEETS])
    save("objects.json", {"bases": {k: new_statics[k] if k in new_statics else every[int(k, 16)] for k in used},
                          "swaps": {"IronManPlainBrown": copies, **forest.DRY}, "refs": refs})

    # Ground paint: each kind's patches, weighted by how much of the point it owns, summed by texture.
    xs, ys = np.meshgrid(m.origin[0] + STEP * np.arange(m.side), m.origin[1] + STEP * np.arange(m.side))
    patches = {"plain": g.PATCHES, "forest": forest.PATCHES,
               "suburb": [p for p in g.PATCHES if p[0] != "IronManTallGrass"],
               "town": [p for p in g.PATCHES if p[0] != "IronManTallGrass"]}
    alpha = {name: np.zeros(xs.shape) for name in
             dict.fromkeys(["IronManForestFloor"] + [p[0] for p in g.PATCHES + forest.PATCHES] + [g.RUIN_GROUND])}
    paint = dict(m.weight)
    if "forest" in paint:
        # Toward the houses the forest's floor breaks up into the grass of open ground.
        kept = edge.floor(xs, ys)
        paint["plain"] = paint.get("plain", 0) + paint["forest"] * (1 - kept)
        paint["forest"] = paint["forest"] * kept
        alpha["IronManForestFloor"] += paint["forest"]
    for kind, weight in paint.items():
        for name, size, share, which in patches[kind]:
            field = g.noise(xs, ys, size, m.seed + which) + .25 * (g.noise(xs, ys, 420, m.seed + 30 + which) - .5)
            # A fixed cut, the plain's share over a wide sample, so repainting a corner changes nothing elsewhere.
            sample = g.noise(*np.meshgrid(np.arange(256) * 300.0, np.arange(256) * 300.0), size, m.seed + which)
            cut = np.quantile(sample, 1 - share)
            patch = weight * np.clip((field - cut) / .12 + .5, 0, 1)
            if name == "IronManTallGrass":
                patch = patch * edge.ramp(xs, ys, *border.TALL_GRASS)
            alpha[name] += patch
    under = np.clip(1 - m.road_distance(xs, ys) / 120, 0, 1)
    for group, x, y, turn in paved:
        under = np.maximum(under, np.clip(1 - ruins.inside(xs, ys, group, x, y, turn) / 120, 0, 1))
    for group, x, y, turn in spots:
        under = np.maximum(under, np.clip(1 - ruins.inside(xs, ys, group, x, y, turn) / 250, 0, 1))
    for name in alpha:
        alpha[name] *= 1 - under
    alpha[g.RUIN_GROUND] = under
    layers = [name for name in alpha if alpha[name].max() > .02]
    np.stack([(np.clip(alpha[n], 0, 1) * 255).astype(np.uint8) for n in layers]).tofile(
        os.path.join(a.site, "paint_near.bin"))
    save("paint.json", {"base": g.BASE, "layers": layers, "textures": textures})

    # Distant ground: the plain's colors, browner where a forest runs to the edge.
    xs, ys = np.meshgrid(far_origin[0] + 256 * np.arange(2 * far - 1), far_origin[1] + 256 * np.arange(2 * far - 1))
    edges = [np.quantile(g.noise(*np.meshgrid(np.arange(256) * 300.0, np.arange(256) * 300.0), size, m.seed + which),
                         1 - share) for _, size, share, which in g.PATCHES]
    color = g.distant(xs, ys, edges, m.seed)
    if "forest" in m.weight:
        inside = m.has(xs, ys)
        w = (m.at(m.weight["forest"], xs, ys) * inside)[..., None]
        color = color * (1 - .6 * w) + np.array(forest.SOIL) * .6 * w
    np.clip(color, 0, 255).astype(np.uint8).tofile(os.path.join(a.site, "distant.bin"))

    name = "".join(c for c in m.info.get("name", "Painted") if c.isalnum()) or "Painted"
    heading = 0.0
    if "arrival" in m.info:
        start = tuple(m.info["arrival"])
    elif m.roads:
        a0, b0, _ = next((r for r in m.roads if r[2]), m.roads[0])
        length = math.dist(a0, b0)
        start = (a0[0] + (b0[0] - a0[0]) / length * 300, a0[1] + (b0[1] - a0[1]) / length * 300)
        heading = math.atan2(b0[0] - a0[0], b0[1] - a0[1])
    else:
        start = (m.origin[0] + m.size / 2, m.origin[1] + m.size / 2)
    save("site.json", {"id": name, "name": name, "worldspace": "IronMan" + name, "blank": True, "offset": [0, 0, 0],
                       "center": [m.origin[0] + m.size // 2, m.origin[1] + m.size // 2], "radius": m.size // 2,
                       "boundary": [], "water": None, "doors": [],
                       "arrival": {"pos": list(start), "heading": round(heading, 3)},
                       "distant_color": g.SOIL, "distant_step": 256})
    print(len(refs), "objects,", len(stores), "shops,", len(built), "houses on roads,", len(wild), "lone ruins,", len(layers), "paint layers")
