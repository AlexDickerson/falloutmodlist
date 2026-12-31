"""The edge between the built zones (suburb, town) and the open ones (forest, plain), for any painted shape.

Modeled on the game's Sanctuary: no trees next to the houses, small and sparse ones further out and the full wood
only well away, saplings and shrubs in between; picket fences along the back of the yards where the wood starts, with
hedges against them, a lone post where the slats are gone, and gaps.

Everything works on one number, the distance to the built zones' edge (above 0 outside them), shifted here and there
by noise so that no step runs parallel to the painted line. All of it comes from the map's seed.
"""
import math
import random
import zlib

import numpy as np
from scipy import ndimage

import ruins
from esm import STEP

BUILT = ("suburb", "town")
# Where each open-ground growth starts and where it is at full strength, in units out from the edge.
RAMPS = {"trees": (100, 1500), "dead trees": (150, 1500), "undergrowth": (50, 1100), "saplings": (-50, 250),
         "brambles": (-100, 900), "shrubs": (-200, 700), "litter": (250, 1300), "stumps and logs": (500, 1500)}
SMALL = .55                     # a tree's size at the very edge of the wood, against its own deep inside
FLOOR = (-100, 1600)            # the forest's ground and grass come in over this
TALL_GRASS = (0, 1200)
# The young growth in front of the wood: name, models, per cell, spacing, scale, per clump, clump radius, then the
# stretch it stands in and whether only a forest has it.
FRINGE = [
    (("young trees", ["TreeMapleForestsmall1", "TreeMapleForestsmall2", "TreeMapleForestsmall3"],
      22, 240, (.5, .9), 3, 500), (130, 1200), True),
    (("fringe saplings", ["TreeSapling01", "TreeSapling02", "TreeSapling03", "TreeSapling04"],
      22, 110, (.6, 1.2), 4, 350), (100, 1000), True),
    (("fringe shrubs", ["DeadShrub01", "DeadShrub02", "DeadShrub03", "DeadShrub05", "DeadShrub06"], 14, 150, (.6, 1.1), 4, 300), (60, 800), False),
]
LINE = 110                      # the fence line runs this far out from the edge
CLEAR_ROAD = 70
# What a run of the line is made of, and its share next to a forest and next to a plain.
RUNS = {"picket": (52, 42), "boards": (14, 10), "hedge": (16, 14), "shrubs": (9, 9), "gap": (7, 22)}
YARD_ROOM = 420                 # no second fence this close to a yard: its own is the edge there
PICKET_LONG = ["PicketFenceB_Long01", "PicketFenceB_Long02"]
PICKET = ["PicketFenceB_Short01", "PicketFenceB_Short02", "PicketFenceB_Short03", "PicketFenceB_Short04"]
ENDS = ["PicketFenceB_EndL01", "PicketFenceB_EndL02", "PicketFenceB_EndR01", "PicketFenceB_EndR02"]
POST = "PicketFenceB_Post01"
BOARDS = ["FenceWoodStr01", "FenceWoodStr02", "FenceWoodStr03"]     # their origin is at one end
# Hedges with their scale range; the game's own long side is their x.
HEDGES = [("HedgeRow01", .65, .95), ("HedgeRow02", .65, .85), ("PrivetHedgePostWar01", .42, .56),
          ("PrivetHedgePostWar03", .48, .66)]
EDGE_SHRUBS = ["DeadShrub01", "DeadShrub02", "DeadShrub03", "DeadShrub05"]


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def brown(name):
    return "IronManPlainBrown" if name.startswith(("DeadShrub", "Bramble")) else None


def turned_rect(x, y, turn, half_w, half_h):
    u = np.array([math.cos(turn), -math.sin(turn)])
    v = np.array([math.sin(turn), math.cos(turn)])
    return np.array([(x, y) + a * half_w * u + b * half_h * v for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def meet(a, b, by=3):
    """Whether two turned rectangles overlap by more than `by`."""
    for r in (a, b):
        for i in (0, 1):
            edge = r[i + 1] - r[i]
            axis = edge / (np.linalg.norm(edge) or 1)
            p, q = a @ axis, b @ axis
            if p.max() <= q.min() + by or q.max() <= p.min() + by:
                return False
    return True


def footprint(base, ref):
    """The turned rectangle a ref covers on the ground, and its height."""
    b, s, turn = base["bounds"], ref.get("scale", 1.0), ref["rot"][2]
    cx, cy = ruins.turned((b[0] + b[3]) / 2 * s, (b[1] + b[4]) / 2 * s, turn)
    x, y = ref["pos"][:2]
    return turned_rect(x + cx, y + cy, turn, (b[3] - b[0]) / 2 * s, (b[4] - b[1]) / 2 * s), (b[5] - b[2]) * s


class Edge:
    def __init__(self, m, noise):
        self.m, self.noise = m, noise
        built = np.zeros((m.side, m.side), bool)
        for kind in BUILT:
            built |= m.raw.get(kind, False)
        self.there = bool(built.any() and not built.all())
        if not self.there:
            return
        out = ndimage.distance_transform_edt(~built) * STEP
        in_ = ndimage.distance_transform_edt(built) * STEP
        self.away = np.where(built, STEP / 2 - in_, out - STEP / 2)
        xs, ys = np.meshgrid(m.origin[0] + STEP * np.arange(m.side), m.origin[1] + STEP * np.arange(m.side))
        self.broad = self.away + (noise(xs, ys, 1500, m.seed + 61) - .5) * 600
        self.ragged = self.broad + (noise(xs, ys, 450, m.seed + 62) - .5) * 500

    def ramp(self, x, y, lo, hi):
        """0 up to `lo` units out from the edge, 1 from `hi` on."""
        if not self.there:
            return np.ones(np.asarray(x).shape)
        return smooth((self.m.at(self.ragged, x, y) - lo) / (hi - lo))

    def factor(self, rule, x, y):
        """The share of a rule's open-ground growth kept at each point."""
        return self.ramp(x, y, *RAMPS[rule]) if rule in RAMPS else 1.0

    def size(self, x, y):
        return SMALL + (1 - SMALL) * self.ramp(x, y, *RAMPS["trees"])

    def floor(self, xs, ys):
        """How much of the forest's own ground each grid point keeps: patchy on the way out, not an even fade."""
        if not self.there:
            return 1.0
        t = self.ramp(xs, ys, *FLOOR)
        return np.clip(t + (self.noise(xs, ys, 600, self.m.seed + 63) - .5) * 1.6 * np.minimum(1, 2 * np.minimum(t, 1 - t)),
                       0, 1)

    def fringe(self, scatter, forms, every, ground, road_distance, spots, paved, areas):
        """Young trees, saplings and shrubs in the stretch between the houses and the full wood."""
        out = []
        if not self.there:
            return out
        m = self.m
        for rule, (near, far), woods in FRINGE:
            seed = zlib.crc32(("%d edge %s" % (m.seed, rule[0])).encode())
            found = scatter(seed, forms, [rule], box=m.box)
            if not found:
                continue
            x, y = np.array([r["pos"][0] for r in found]), np.array([r["pos"][1] for r in found])
            d = m.at(self.ragged, x, y)
            chance = smooth((d - near) / 200) * smooth((far - d) / 400)
            wild = 1 - sum(m.at(m.raw[k], x, y) for k in BUILT if k in m.raw)
            forest = m.at(m.weight["forest"], x, y) if "forest" in m.weight else np.zeros(len(x))
            chance = chance * wild * (forest if woods else np.maximum(forest, .5))
            keep = road_distance(x, y) > 220
            for group, sx, sy, turn in spots:
                keep &= ruins.inside(x, y, group, sx, sy, turn) > 100
            for group, sx, sy, turn in paved:
                keep &= ruins.inside(x, y, group, sx, sy, turn) > 100
            for a in areas:
                keep &= ~((x > a[0] - 80) & (x < a[2] + 80) & (y > a[1] - 80) & (y < a[3] + 80))
            for r, wanted, p in zip(found, keep, chance):
                px, py = r["pos"][:2]
                if not wanted or zlib.crc32(("%s %d %d" % (rule[0], round(px), round(py))).encode()) / 2 ** 32 >= p:
                    continue
                name = every[int(r["base"], 16)]["edid"]
                r["id"] = "g:edge:%s:%d_%d" % (name, round(px), round(py))
                r["pos"][2] = round(ground(px, py) - 4, 1)
                if brown(name):
                    r["swap"] = brown(name)
                out.append(r)
        return out

    # ---- the line of fences and hedges

    def contours(self, level):
        """The lines where `broad` crosses `level`, as lists of world points (marching squares)."""
        a, m = self.broad - level, self.m
        links = {}

        def cross(p, q):
            t = a[p] / (a[p] - a[q])
            return (m.origin[0] + STEP * (p[1] + (q[1] - p[1]) * t), m.origin[1] + STEP * (p[0] + (q[0] - p[0]) * t))

        high = a > 0
        mixed = (high[:-1, :-1] != high[1:, :-1]) | (high[:-1, :-1] != high[:-1, 1:]) | (high[:-1, :-1] != high[1:, 1:])
        for j, i in zip(*np.nonzero(mixed)):
            corners = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)]
            cut = [tuple(sorted((corners[k], corners[(k + 1) % 4]))) for k in range(4)
                   if high[corners[k]] != high[corners[(k + 1) % 4]]]
            for k in range(0, len(cut), 2):
                e, f = cut[k], cut[k + 1]
                links.setdefault(e, []).append(f)
                links.setdefault(f, []).append(e)
        lines, seen = [], set()
        # Open lines from their ends first, then the closed ones.
        for start in sorted(links, key=lambda e: (len(links[e]) != 1, e)):
            if start in seen:
                continue
            line, at = [], start
            while at is not None:
                seen.add(at)
                line.append(cross(*at))
                at = next((n for n in links[at] if n not in seen), None)
            if len(links[start]) == 2 and len(line) > 2:
                line.append(line[0])
            if len(line) > 1:
                lines.append(line)
        return lines

    def line(self, forms, every, ground, road_distance, spots, paved, areas, refs):
        """Fences, hedges and shrubs along the edge. Returns (refs to add, ids of growth to drop, counts)."""
        out, taken, counts = [], [], {"pieces": 0, "off the map or a road": 0, "on paving": 0, "at a building": 0,
                                      "in a yard": 0, "into another piece": 0}
        if not self.there:
            return out, [], counts
        m = self.m
        by_form = {"%08X" % f: v for f, v in every.items()}
        obstacles = []
        for r in refs:
            base = by_form.get(r["base"])
            if base is None or r["id"].startswith(("g:", "y:DeadShrub")) or base["model"].lower().startswith("landscape\\"):
                continue
            rect, height = footprint(base, r)
            if height > 16:
                obstacles.append(rect)
        middles = np.array([o.mean(0) for o in obstacles] or [(1e9, 1e9)])
        radii = np.array([np.linalg.norm(o[0] - o[2]) / 2 for o in obstacles] or [0.0])

        def why(rect, soft=(), room=-24):
            """`room` is how far off a yard's lot the piece has to stay; below 0 it may reach into it."""
            x, y = rect[:, 0], rect[:, 1]
            # The corners, the sides' middles and the middle.
            pts = np.concatenate([rect, (rect + np.roll(rect, 1, 0)) / 2, rect.mean(0)[None]])
            px, py = pts[:, 0], pts[:, 1]
            if not m.has(x, y).all() or road_distance(px, py).min() < CLEAR_ROAD:
                return "off the map or a road"
            if any((ruins.inside(px, py, *s) < 30).any() for s in paved):
                return "on paving"
            if any((ruins.inside(px, py, *s) < 0).any() for s in spots):
                return "at a building"
            if any(((px > a[0] - room) & (px < a[2] + room) & (py > a[1] - room) & (py < a[3] + room)).any() for a in areas):
                return "in a yard"
            c = rect.mean(0)
            reach = np.linalg.norm(rect[0] - c)
            near = np.flatnonzero(np.linalg.norm(middles - c, axis=1) < radii + reach)
            if any(obstacles and meet(rect, obstacles[i]) for i in near):
                return "into another piece"
            if any(meet(rect, t, 6) for t in taken if not any(t is s for s in soft)):
                return "into another piece"
            return None

        def put(name, x, y, turn, scale=1.0, lift=0.0, soft=(), shrink=1.0, room=-24):
            """`shrink` narrows the tested rectangle: a hedge's leaves may reach over what its stems may not."""
            ref = {"id": "f:%s:%d_%d" % (name, round(x), round(y)), "base": forms[name],
                   "pos": [round(x, 1), round(y, 1), round(ground(x, y) + lift, 1)],
                   "rot": [0.0, 0.0, round(turn % (2 * math.pi), 4)], "scale": round(scale, 2), "source": "yard"}
            rect, _ = footprint(every[int(forms[name], 16)], ref)
            c = rect.mean(0)
            rect = c + (rect - c) * shrink
            reason = why(rect, soft, room)
            if reason:
                counts[reason] += 1
                return None
            if brown(name):
                ref["swap"] = brown(name)
            out.append(ref)
            taken.append(rect)
            counts["pieces"] += 1
            return rect

        for line in self.contours(LINE):
            points = simplify(line, 100)
            lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
            total = sum(lengths)
            if total < 400:
                continue
            rng = random.Random("%d edge line %d %d" % (m.seed, round(line[0][0]), round(line[0][1])))

            def at(s):
                """The point `s` along the line and the direction there."""
                for (a, b), length in zip(zip(points, points[1:]), lengths):
                    if s <= length or b is points[-1]:
                        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
                        return (a[0] + u[0] * s, a[1] + u[1] * s), u
                    s -= length

            def corner(s):
                """How far on the straight stretch at `s` ends."""
                end = 0.0
                for length in lengths:
                    end += length
                    if end > s + 1:
                        return end - s
                return total - s

            def side(p, u):
                """The unit across the line that points away from the houses."""
                n = (-u[1], u[0])
                a, b = (float(m.at(self.away, p[0] + n[0] * k, p[1] + n[1] * k)) for k in (300, -300))
                return n if a >= b else (-n[0], -n[1])

            s, last = rng.uniform(0, 200), "gap"
            grown = None                        # the hedge piece before, which the next one grows into
            while s < total - 100:
                p, _ = at(s)
                woods = "forest" in m.weight and float(m.at(m.weight["forest"], *p)) > .3
                kinds = [k for k in RUNS if k != last or k in ("picket", "hedge")]
                kind = rng.choices(kinds, [RUNS[k][0 if woods else 1] for k in kinds])[0]
                long = (rng.uniform(300, 700) if kind == "gap" else rng.uniform(400, 900) if kind == "hedge"
                        else rng.uniform(600, 1700))
                end, first, last = min(s + long, total), True, kind
                if kind == "gap":
                    s = end
                    continue
                while s < end - 40:
                    room = corner(s)
                    if room < 50:                       # step round the corner
                        s += room + 2
                        continue
                    if kind == "hedge":
                        name, lo, hi = rng.choice(HEDGES)
                        scale = rng.uniform(lo, hi)
                        b = every[int(forms[name], 16)]["bounds"]
                        size = (b[3] - b[0]) * scale
                        (px, py), u = at(s + size / 2)
                        n = side((px, py), u)
                        off = rng.uniform(-30, 30)
                        grown = put(name, px + n[0] * off, py + n[1] * off,
                                    math.atan2(-u[1], u[0]) + rng.choice((0, math.pi)), scale, lift=-14.0,
                                    soft=[grown] if grown is not None else (), shrink=.7)
                        s += size * rng.uniform(.55, .7)
                        continue
                    if kind == "shrubs":
                        (px, py), u = at(s)
                        n = side((px, py), u)
                        off = rng.uniform(-90, 90)
                        put(rng.choice(EDGE_SHRUBS), px + n[0] * off, py + n[1] * off, rng.uniform(0, 6.28),
                            rng.uniform(.7, 1.15), lift=-6.0, shrink=.5)
                        s += rng.uniform(100, 280)
                        continue
                    heading = None
                    if kind == "boards":
                        name, size = rng.choice(BOARDS), 128
                    elif first or s + 300 > end:        # a broken piece at each end of a picket run
                        name, size = rng.choice(ENDS), 132
                    elif room > 265 and rng.random() < .4:
                        name, size = rng.choice(PICKET_LONG), 265
                    else:
                        name, size = rng.choice(PICKET), 130
                    first = False
                    if size > room + 40:
                        s += room + 2
                        continue
                    (ax, ay), u = at(s)
                    mid, _ = at(s + size / 2)
                    heading = math.atan2(-u[1], u[0])
                    where = (ax, ay) if kind == "boards" else mid
                    fallen = rng.random() < .08
                    s += size
                    if fallen:                          # the slats are gone, a post still stands
                        if kind == "picket":
                            put(POST, *mid, heading, room=YARD_ROOM)
                        continue
                    piece = put(name, *where, heading, lift=-6.0 if kind == "boards" else -2.0, room=YARD_ROOM)
                    # A hedge grown against the fence, on the side away from the houses.
                    if piece is not None and rng.random() < .09:
                        hedge, lo, hi = rng.choice(HEDGES[2:])
                        n = side(mid, u)
                        put(hedge, mid[0] + n[0] * 130, mid[1] + n[1] * 130, heading + rng.choice((0, math.pi)),
                            rng.uniform(lo * .8, lo), lift=-8.0, soft=[t for t in taken[-4:]], shrink=.55)

        # Scattered growth stands aside: what would grow through a fence or out of a hedge goes.
        drop = []
        if taken:
            mid = np.array([t.mean(0) for t in taken])
            for r in refs:
                if not r["id"].startswith(("g:", "y:DeadShrub")):
                    continue
                x, y = r["pos"][:2]
                trunk = turned_rect(x, y, 0.0, 45, 45)
                if any(meet(trunk, taken[i]) for i in np.flatnonzero(np.linalg.norm(mid - (x, y), axis=1) < 600)):
                    drop.append(r["id"])
        return out, drop, counts


def simplify(line, tolerance):
    """The line with no point further than `tolerance` from the straight stretches that replace it."""
    if len(line) < 3:
        return line
    a, b = np.array(line[0]), np.array(line[-1])
    pts = np.array(line[1:-1])
    d = b - a
    if not d.any():                 # a closed line: split it at its far side
        k = int(np.linalg.norm(pts - a, axis=1).argmax())
    else:
        t = np.clip((pts - a) @ d / (d @ d), 0, 1)
        off = np.linalg.norm(pts - a - t[:, None] * d, axis=1)
        k = int(off.argmax())
        if off[k] <= tolerance:
            return [line[0], line[-1]]
    return simplify(line[:k + 2], tolerance)[:-1] + simplify(line[k + 1:], tolerance)
