"""Clutter on a town's shops: pipe runs, fuse boxes and air conditioners on the walls, vents on the roofs, dumpsters
and stores in the back lots of the shops that are no homes, and now and then one of Concord's plutonium well pumps.

Every shop of a town is dressed on its own, once the town is laid out. A piece is measured by its object bounds and
only placed where that box cuts none of the shop's triangles, covers no window, door or other piece, leaves the way
out of every door free, stands in no neighbor, and, if it stands on the ground, not on a sidewalk or road. A wall
piece also needs a flat stretch of wall with a margin around it, a roof piece roof under all of it. `dress` counts
what it turns down.
"""
import collections
import math
import random
import struct

import numpy as np

import lod
import ruins
import shortgrass

# Wall pieces: (EditorIDs placed together, heading that turns them out of the wall, lowest and highest origin). The
# game's longer and two-story pipe runs are too big for a shop.
RUNS = [(("WallGreeb1x1_0%d" % i,), 0, 20, 200) for i in range(1, 7)]
UNITS = [(("ACUnit01_Dest",), 0, 230, 380), (("ACUnit02_Dest",), 0, 200, 380), (("Fusebox",), 90, 90, 160),
         (("StandpipePipe0", "StandpipePipe90"), 0, 80, 100)]
ROOF = ["RoofVent01", "RoofVent02", "RoofVent03", "PlayerHouse_HvacUnit01", "PowerGreeb01"]
HOMES = ("cottage",)            # designs that are homes: no back lot
# A back lot is made of these groups. Each member: (EditorIDs to pick from, along the wall, out from it, the member it
# stands on or None, heading against the wall's, most it may be turned by chance), all in degrees and units.
BARRELS = ("MetalBarrelStatic01", "MetalBarrelStatic01", "WoodBarrel01")
CRATES = ("WoodCrate01", "WoodCrate02")
# Members stand with their backs to the wall unless given more room. A stacked one is placed from its support.
LOT = {
    "dumpster": [(("TrashBinStatic01", "TrashBinStatic02"), 0, 0, None, 0, 3),
                 (("TrashCanMetal",), 135, 0, None, 0, 180), (("TrashCanMetal",), 198, 8, None, 0, 180)],
    "pallets": [(("WoodPallet01", "WoodPallet02"), 0, 0, None, 0, 6), (CRATES, -30, 14, 0, 0, 12),
                (CRATES, 30, -16, 0, 90, 12), (CRATES, -28, 8, 1, 0, 25)],
    "barrels": [(BARRELS, 0, 0, None, 0, 180), (BARRELS, 58, 4, None, 0, 180), (BARRELS, 28, 58, None, 0, 180),
                (BARRELS, 122, 0, None, 0, 180)],
    "crates": [(CRATES, 0, 0, None, 0, 10), (CRATES, 58, 0, None, 0, 10), (CRATES, 2, 0, 0, 90, 20),
               (("WoodBox01Static",), 108, 0, None, 0, 40)],
    "odds": [(("Handcart01",), 0, 0, None, 0, 25), (("CinderBlocks09", "CinderBlocks08"), 92, 0, None, 0, 4),
             (("Cardboard_Box_Empty01_CustomStatic",), 180, 0, None, 0, 45)],
}
PUMP_CHANCE = .35               # of a town having a pump at all
PUMP_WALL = (-385, -316)        # in the brick block's frame: the middle of its pump's foot, at the wall
PUMP_HEIGHT = 900               # lowest a building may be to carry it
FLAT, BUMP = 14, 5              # most a wall piece's stretch of wall may be out of plane, and off a tilted plane
MARGIN = 14                     # wall left around a wall piece, past the frames of windows
_meshes = {}


def triangles(model, meshes):
    """(n, 3, 3) of a mesh's triangles in its own frame."""
    if model not in _meshes:
        import plain        # which imports the painter, which imports this
        (_, data), = plain.vanilla(meshes, [model], "meshes").items()
        head, blocks, _, _ = lod.parse_bytes(data)
        found = [np.zeros((0, 3, 3))]
        for kind, b in zip(shortgrass.block_types(head, len(blocks)), blocks):
            if kind not in shortgrass.SHAPES:
                continue
            p = 8 + 4 * struct.unpack_from("<I", b, 4)[0] + 4 + 4
            move = np.array(struct.unpack_from("<3f", b, p))
            desc, faces, count, size = struct.unpack_from("<QIHI", b, p + 84)
            p += 102
            if not size:
                continue
            stride, kind_of = (desc & 0xF) * 4, "<f4" if desc >> 44 & 0x400 else "<f2"
            v = np.array([np.frombuffer(b, kind_of, 3, p + i * stride) for i in range(count)], float) + move
            found.append(v[np.frombuffer(b, "<u2", faces * 3, p + count * stride).reshape(faces, 3)])
        _meshes[model] = np.concatenate(found)
    return _meshes[model]


def matrix(rot):
    """The turn of a reference's three angles, clockwise, Z first."""
    out = np.eye(3)
    for axis, a in enumerate(rot):
        c, s = math.cos(a), math.sin(a)
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        m = np.eye(3)
        m[i, i] = m[j, j] = c
        m[i, j], m[j, i] = s, -s
        out = out @ m
    return out


def cuts(tris, low, high):
    """Whether any triangle runs through the box from `low` to `high` (separating axes)."""
    low, high = np.array(low, float), np.array(high, float)
    if (high <= low).any():
        return False
    near = ((tris.max(1) > low) & (tris.min(1) < high)).all(1)
    if not near.any():
        return False
    half = (high - low) / 2
    t = tris[near] - (low + high) / 2
    edges = np.stack([t[:, 1] - t[:, 0], t[:, 2] - t[:, 1], t[:, 0] - t[:, 2]], 1)
    apart = np.zeros(len(t), bool)
    normal = np.cross(edges[:, 0], edges[:, 1])
    apart |= np.abs((normal * t[:, 0]).sum(1)) > np.abs(normal) @ half
    for axis in np.eye(3):
        for k in range(3):
            a = np.cross(axis, edges[:, k])
            p = (t * a[:, None]).sum(2)
            reach = np.abs(a) @ half
            apart |= (p.min(1) > reach) | (p.max(1) < -reach)
    return bool((~apart).any())


def hits(tris, points, axis):
    """For each point, the coordinate along `axis` of every triangle over it: (points, triangles), NaN where none."""
    u, v = [i for i in range(3) if i != axis]
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    d = (b[:, v] - c[:, v]) * (a[:, u] - c[:, u]) + (c[:, u] - b[:, u]) * (a[:, v] - c[:, v])
    ok = np.abs(d) > 1e-6
    a, b, c, d = a[ok], b[ok], c[ok], d[ok]
    pu, pv = points[:, :1] - c[:, u], points[:, 1:] - c[:, v]
    l1 = ((b[:, v] - c[:, v]) * pu + (c[:, u] - b[:, u]) * pv) / d
    l2 = ((c[:, v] - a[:, v]) * pu + (a[:, u] - c[:, u]) * pv) / d
    l3 = 1 - l1 - l2
    inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
    return np.where(inside, l1 * a[:, axis] + l2 * b[:, axis] + l3 * c[:, axis], np.nan)


def cast(tris, points, axis, low):
    """The first (`low`) or last surface along `axis` at each point, NaN where there is none."""
    u, v = [i for i in range(3) if i != axis]
    if len(points):
        lo, hi = points.min(0) - 1, points.max(0) + 1
        near = ((tris[:, :, u].max(1) >= lo[0]) & (tris[:, :, u].min(1) <= hi[0])
                & (tris[:, :, v].max(1) >= lo[1]) & (tris[:, :, v].min(1) <= hi[1]))
        tris = tris[near]
    h = hits(tris, points, axis)
    some = ~np.isnan(h).all(1) if h.shape[1] else np.zeros(len(points), bool)
    out = np.full(len(points), np.nan)
    if some.any():
        out[some] = (np.nanmin if low else np.nanmax)(h[some], axis=1)
    return out


def grid(x1, x2, y1, y2, step):
    xs, ys = np.meshgrid(np.linspace(x1, x2, max(3, int((x2 - x1) // step) + 2)),
                         np.linspace(y1, y2, max(3, int((y2 - y1) // step) + 2)))
    return np.stack([xs.ravel(), ys.ravel()], 1)


def turned_box(low, high, turn):
    """The box around a box turned clockwise by `turn` about the up axis."""
    c = [ruins.turned(x, y, turn) for x in (low[0], high[0]) for y in (low[1], high[1])]
    return ((min(p[0] for p in c), min(p[1] for p in c), low[2]),
            (max(p[0] for p in c), max(p[1] for p in c), high[2]))


def tilted_box(low, high, rot):
    """The box around a box turned by a reference's three angles."""
    corners = np.array([(x, y, z) for x in (low[0], high[0]) for y in (low[1], high[1])
                        for z in (low[2], high[2])]) @ matrix(rot).T
    return tuple(corners.min(0)), tuple(corners.max(0))


class Side:
    """A side of a shop, seen so that it faces -y. `heading` is the way out of it: 0 front, 180 back (of a shop
    whose front is -y)."""

    def __init__(self, shape, heading):
        self.turn = math.radians(heading)
        self.tris = shape.solid @ matrix((0, 0, -self.turn)).T
        v = self.tris.reshape(-1, 3)
        self.x1, self.x2 = v[:, 0].min(), v[:, 0].max()
        # The wall's own depth: what most of the side shows at head height.
        xs, zs = np.meshgrid(np.linspace(self.x1 + 40, self.x2 - 40, 13), shape.ground + np.array([80.0, 180, 420]))
        d = cast(self.tris, np.stack([xs.ravel(), zs.ravel()], 1), 1, True)
        self.depth = float(np.nanmedian(d)) if (~np.isnan(d)).any() else None

    def wall(self, x1, x2, z1, z2):
        """How far out the wall is over a stretch, if it is one flat piece of this side's wall."""
        points = grid(x1, x2, z1, z2, 12)
        d = cast(self.tris, points, 1, True)
        if np.isnan(d).any() or np.ptp(d) > FLAT or abs(d.min() - self.depth) > 40:
            return None
        plane = np.c_[points, np.ones(len(points))]
        if np.abs(plane @ np.linalg.lstsq(plane, d, rcond=None)[0] - d).max() > BUMP:
            return None
        return float(d.min())

    def outermost(self, x1, x2, z1, z2):
        """The furthest anything of the building reaches out over a stretch, None where there is no wall at all."""
        d = cast(self.tris, grid(x1, x2, z1, z2, 14), 1, True)
        if np.isnan(d).mean() > .3 or (d[~np.isnan(d)].min() < self.depth - 160):
            return None
        return float(np.nanmin(d))


class Shape:
    """What a design's shop is made of, in its own frame: the building's triangles, the boxes of everything else
    and the ways out of its doors."""

    def __init__(self, known, group, meshes):
        self.ground = group["ground"]
        solid, self.pieces, self.openings, self.ways = [], [], [], []
        for r in group["refs"]:
            base, model = known[r[1]], r[2]
            box = ruins.box(base, r)
            # Flat pieces (windows, signs) have no depth in their bounds: give every box some.
            box = (tuple(v - 4 for v in box[:2]) + (box[2],), tuple(v + 4 for v in box[3:5]) + (box[5],))
            door = base["type"] == "DOOR" or "doorframe" in base["edid"].lower()
            if door or base["edid"].startswith("Bld02AddWin") or "signage" in model or base["edid"].startswith(
                    ("BldAwning", "BldgAddOn", "LooseBoard")):
                self.openings.append(box)
            if model.startswith(("architecture\\", "scol\\")) and base["type"] != "DOOR":
                solid.append(triangles(base["model"], meshes) * r[5] @ matrix(r[4]).T + r[3])
            elif box[1][2] - box[0][2] > 20:        # flat litter is stood on
                self.pieces.append(box)
            if door and box[0][2] - self.ground < 150:
                (x1, y1, z1), (x2, y2, z2) = box
                if x2 - x1 >= y2 - y1:      # a door in a wall along x: the way out goes away from the middle
                    out = 1 if y1 + y2 > 0 else -1
                    self.ways.append(((x1 - 20, y2 if out > 0 else y1 - 230, z1),
                                      (x2 + 20, y2 + 230 if out > 0 else y1, z2)))
                else:
                    out = 1 if x1 + x2 > 0 else -1
                    self.ways.append(((x2 if out > 0 else x1 - 230, y1 - 20, z1),
                                      (x2 + 230 if out > 0 else x1, y2 + 20, z2)))
        self.solid = np.concatenate(solid)
        self.front = math.degrees(group["front"])
        self._sides = {}

    def side(self, heading):
        heading %= 360
        if heading not in self._sides:
            self._sides[heading] = Side(self, heading)
        return self._sides[heading]


def overlaps(low, high, boxes, by=2):
    return any(all(low[i] < b[1][i] - by and b[0][i] < high[i] - by for i in range(3)) for b in boxes)


class Dresser:
    """Dresses one shop of a town. `outside(low, high, ground)` says why a box of the shop's frame cannot stand
    where it is in the town, or None; `lift(x, y)` is how far the town's ground is above the shop's at a point."""

    def __init__(self, known, shape, rng, outside, lift, rejected):
        self.known, self.shape, self.rng = known, shape, rng
        self.outside, self.lift, self.rejected = outside, lift, rejected
        self.form = {v["edid"]: f for f, v in known.items()}
        self.out, self.taken = [], []

    def bounds(self, edid):
        b = self.known[self.form[edid]]["bounds"]
        return b[:3], b[3:]

    def why(self, low, high, ground_piece, under=()):
        """Why a box of the shop's frame is no place for a piece, or None."""
        shape = self.shape
        if overlaps(low, high, shape.openings):
            return "over a window, door or sign"
        if overlaps(low, high, [b for b in shape.pieces + self.taken if b not in under]):
            return "into another piece"
        if low[2] - shape.ground < 150 and overlaps(low, high, shape.ways):
            return "in the way out of a door"
        return self.outside(low, high, ground_piece)

    def refuse(self, reason):
        self.rejected[reason] += 1
        return False

    def add(self, edid, pos, rot, box):
        self.out.append((edid, *pos, rot))
        self.taken.append(box)

    def hang(self, side, pieces, out_of_wall, low, high, tries=40):
        if side.depth is None:
            return False
        h = math.radians(out_of_wall)
        boxes = [turned_box(*self.bounds(e), h) for e in pieces]
        left, right = min(b[0][0] for b in boxes), max(b[1][0] for b in boxes)
        front = min(b[0][1] for b in boxes)
        bottom, top = min(b[0][2] for b in boxes), max(b[1][2] for b in boxes)
        for _ in range(tries):
            if side.x2 - side.x1 < right - left + 2 * MARGIN:
                return self.refuse("wider than the wall")
            x = self.rng.uniform(side.x1 + MARGIN - left, side.x2 - MARGIN - right)
            z = self.shape.ground + self.rng.uniform(low, high)
            z = max(z, self.shape.ground + 4 - bottom)          # nothing into the pavement
            y = side.wall(x + left - MARGIN, x + right + MARGIN, z + bottom - MARGIN / 2, z + top + MARGIN)
            if y is None:
                self.refuse("no flat wall that size (window, edge or roofline)")
                continue
            y -= 1
            # What stands out of the wall must be clear of the building.
            if cuts(side.tris, (x + left + 1, y + front, z + bottom + 1), (x + right - 1, y - 3, z + top - 1)):
                self.refuse("into the building")
                continue
            whole = turned_box((x + left, y + front, z + bottom), (x + right, y, z + top), side.turn)
            reason = self.why(*whole, z + bottom - self.shape.ground < 60 and -front > 40)
            if reason:
                self.refuse(reason)
                continue
            wx, wy = ruins.turned(x, y, side.turn)
            for e in pieces:
                self.out.append((e, wx, wy, z, [0.0, 0.0, (side.turn + h) % (2 * math.pi)]))
            self.taken.append(whole)
            return True
        return False

    def walls(self, side, pool, count):
        for piece in self.rng.sample(pool, len(pool)):
            if not count:
                return
            count -= self.hang(side, *piece)

    def roof(self, wanted):
        shape, front = self.shape, self.shape.side(self.shape.front - 180)
        v = front.tris.reshape(-1, 3)
        for edid in self.rng.sample(ROOF, len(ROOF)):
            if not wanted:
                break
            for _ in range(30):
                h = self.rng.choice((0, 1, 2, 3)) * math.pi / 2
                low, high = turned_box(*self.bounds(edid), h)
                x = self.rng.uniform(front.x1 + 20 - low[0], front.x2 - 20 - high[0])
                y = (front.depth or 0.0) + self.rng.uniform(70, 300)
                top = cast(front.tris, grid(x + low[0] - 8, x + high[0] + 8, y + low[1] - 8, y + high[1] + 8, 24),
                           2, False)
                if np.isnan(top).any() or np.ptp(top) > 24 or top.min() - shape.ground < 230:
                    self.refuse("over the roof's edge or a step in it")
                    continue
                z = float(top.min()) - 3
                box = ((x + low[0], y + low[1], z + low[2]), (x + high[0], y + high[1], z + high[2]))
                if cuts(front.tris, (box[0][0], box[0][1], float(top.max()) + 6), box[1]):
                    self.refuse("into the building")
                    continue
                whole = turned_box(*box, front.turn)
                reason = self.why(*whole, False)
                if reason:
                    self.refuse(reason)
                    continue
                self.add(edid, (*ruins.turned(x, y, front.turn), z), [0.0, 0.0, (front.turn + h) % (2 * math.pi)],
                         whole)
                wanted -= 1
                break

    def cluster(self, side, members, tries=30):
        """One group of a back lot against a side's wall. The first member decides where; others that do not fit
        are left out."""
        if side.depth is None:
            return False
        picks = [(self.rng.choice(m[0]), m) for m in members]
        ground = self.shape.ground
        for _ in range(tries):
            start = self.rng.uniform(side.x1 + 30, side.x2 - 30)
            gap = self.rng.uniform(4, 14)
            low, high = self.bounds(picks[0][0])
            wall = side.outermost(start + low[0], start + high[0], ground + 10, ground + 90)
            if wall is None:
                self.refuse("no wall behind it")
                continue
            made = {}       # member number: (its box in the side's frame, in the shop's frame)
            for n, (edid, (_, along, out, on, heading, loose)) in enumerate(picks):
                if on is not None and on not in made:
                    continue
                h = math.radians(heading + self.rng.uniform(-loose, loose))
                low, high = turned_box(*self.bounds(edid), h)
                x = start + along
                y = made[on][2] - out if on is not None else wall - gap - high[1] - out
                base = made[on][0][1][2] if on is not None else ground + self.lift(*ruins.turned(x, y, side.turn))
                z = base - low[2]
                box = ((x + low[0], y + low[1], z + low[2]), (x + high[0], y + high[1], z + high[2]))
                under = [made[on][1]] if on is not None else []
                if on is not None:          # and whatever that one stands on
                    under += [made[k][1] for k in made if k == picks[on][1][3]]
                whole = turned_box(*box, side.turn)
                if box[0][0] < side.x1 or box[1][0] > side.x2:
                    reason = "past the end of the wall"
                elif cuts(side.tris, (box[0][0] + 1, box[0][1] + 1, box[0][2] + 8),
                          (box[1][0] - 1, box[1][1] - 1, box[1][2] - 1)):
                    reason = "into the building"
                else:
                    reason = self.why(*whole, on is None, under)
                if reason:
                    self.refuse(reason)
                    if not n:
                        break
                    continue
                self.add(edid, (*ruins.turned(x, y, side.turn), z), [0.0, 0.0, (side.turn + h) % (2 * math.pi)],
                         whole)
                made[n] = (box, whole, y)
            if made:
                return True
        return False

    def pump(self, parts):
        """Concord's pump with its fallen tank, on a back or side wall high enough to carry it. All of it must fit."""
        shape = self.shape
        if shape.solid[:, :, 2].max() - shape.ground < PUMP_HEIGHT:
            return False
        for heading in [shape.front] + self.rng.sample([shape.front - 90, shape.front + 90], 2):
            side = shape.side(heading)
            if side.depth is None:
                continue
            for x in self.rng.sample(list(np.arange(side.x1 + 170, side.x2 - 170, 48.0)),
                                     len(np.arange(side.x1 + 170, side.x2 - 170, 48.0))):
                wall = side.outermost(x - 100, x + 100, shape.ground + 40, shape.ground + 850)
                if wall is None:
                    continue
                made, reason = [], None
                for edid, (dx, dy, dz), rot in parts:
                    low, high = tilted_box(*self.bounds(edid), rot)
                    box = ((x + dx + low[0], wall + dy + low[1], shape.ground + dz + low[2]),
                           (x + dx + high[0], wall + dy + high[1], shape.ground + dz + high[2]))
                    if box[1][1] > wall + 20:           # the top, which lies on the roof
                        inner = ((box[0][0] + 12, box[0][1] + 12, box[0][2] + 24), box[1])
                    else:
                        inner = ((box[0][0] + 6, box[0][1] + 6, max(box[0][2], shape.ground) + 8),
                                 (box[1][0] - 6, min(box[1][1], wall - 3), box[1][2] - 6))
                    whole = turned_box(*box, side.turn)
                    if cuts(side.tris, *inner):
                        reason = "into the building"
                    else:
                        reason = self.why(*whole, dz < 300)
                    if reason:
                        break
                    made.append((edid, (*ruins.turned(x + dx, wall + dy, side.turn), shape.ground + dz),
                                 ruins.turned_rotation(rot, side.turn), whole))
                if reason:
                    self.refuse("pump: " + reason)
                    continue
                for piece in made:
                    self.add(*piece)
                return True
        return False


def dress(dresser, name, kind):
    """The wall and roof pieces and the back lot of one shop."""
    d, shape, rng = dresser, dresser.shape, dresser.rng
    back = shape.side(shape.front)
    if kind == "shop":
        front = shape.side(shape.front - 180)
        sides = [shape.side(shape.front - 90), shape.side(shape.front + 90)]
        d.walls(front, RUNS, rng.choice((0, 1, 1)))
        d.walls(front, UNITS, rng.choice((1, 1, 2)))
        d.walls(back, RUNS, rng.choice((0, 1, 1)))
        d.walls(back, UNITS, 1)
        for side in sides:
            d.walls(side, RUNS + UNITS, rng.choice((0, 1, 1)))
        d.roof(rng.randint(1, 3))
    if not name.startswith(HOMES):
        wanted = rng.randint(2, 4)
        first = ["dumpster"] if rng.random() < .65 else []
        others = rng.sample([k for k in LOT if k != "dumpster"], len(LOT) - 1)
        for group in first + others:
            if not wanted:
                break
            wanted -= d.cluster(back, LOT[group])
    return d.out


def furnish(known, stores, pads, refs, road_distance, paved, ground, meshes, seed):
    """Dress every shop of a laid out town. `stores` are (group, x, y, turn) with their `pads` (ground heights),
    `refs` everything placed so far, `paved` the sidewalks' spots and `ground(x, y)` the terrain's height.
    Returns (refs to add, ids of scattered growth to drop, what was turned down by reason, pieces placed, whether
    the town has its pump)."""
    by_form = {"%08X" % f: v for f, v in known.items()}
    forms = {v["edid"]: "%08X" % f for f, v in known.items()}

    def rect(x, y, turn, half_w, half_h):
        u = np.array([math.cos(turn), -math.sin(turn)])
        v = np.array([math.sin(turn), math.cos(turn)])
        return np.array([(x, y) + a * half_w * u + b * half_h * v for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    def meet(a, b):
        """Whether two turned rectangles overlap."""
        for r in (a, b):
            for i in (0, 1):
                edge = r[i + 1] - r[i]
                axis = edge / (np.linalg.norm(edge) or 1)
                p, q = a @ axis, b @ axis
                if p.max() <= q.min() + 3 or q.max() <= p.min() + 3:
                    return False
        return True

    def brush(r):
        """Scattered growth, and the yards' dead shrubs: it gives way to what is set down."""
        return r["id"].startswith(("g:", "y:DeadShrub", "y:Bramble"))

    def standing(r):
        base = by_form.get(r["base"])
        if base is None or brush(r) or base["model"].lower().startswith("landscape\\"):
            return None
        b, s = base["bounds"], r.get("scale", 1.0)
        if (b[5] - b[2]) * s <= 16:
            return None
        turn = r["rot"][2]
        cx, cy = ruins.turned((b[0] + b[3]) / 2 * s, (b[1] + b[4]) / 2 * s, turn)
        x, y, z = r["pos"]
        return (rect(x + cx, y + cy, turn, (b[3] - b[0]) / 2 * s, (b[4] - b[1]) / 2 * s), z + b[2] * s,
                z + b[5] * s)

    obstacles = [(r["id"], o) for r in refs for o in [standing(r)] if o]
    slabs = [rect(x, y, turn, g["half"][0], g["half"][1]) for g, x, y, turn in paved]
    middles = np.array([s.mean(0) for s in slabs] or [(1e9, 1e9)])
    shapes, rejected, added, mine = {}, collections.Counter(), [], []

    def dresser(n, spot, pad, rng):
        group, sx, sy, turn = spot
        if group["name"] not in shapes:
            shapes[group["name"]] = Shape(known, group, meshes)
        shape = shapes[group["name"]]
        own = ".%d_%d" % (round(sx), round(sy))

        def world(x, y):
            dx, dy = ruins.turned(x, y, turn)
            return sx + dx, sy + dy

        def lift(x, y):
            return ground(*world(x, y)) - pad

        def outside(low, high, ground_piece):
            corners = np.array([world(x, y) for x, y in ((low[0], low[1]), (high[0], low[1]), (high[0], high[1]),
                                                         (low[0], high[1]))])
            z1, z2 = pad + low[2] - shape.ground, pad + high[2] - shape.ground
            centre = corners.mean(0)
            reach = np.linalg.norm(corners - centre, axis=1).max()
            for ident, (other, lo, hi) in obstacles:
                if ident.endswith(own) or lo >= z2 - 3 or hi <= z1 + 3:
                    continue
                if np.linalg.norm(other.mean(0) - centre) < reach + np.linalg.norm(other[0] - other[2]) / 2 \
                        and meet(corners, other):
                    return "into a neighbor"
            if ground_piece:
                for i in np.flatnonzero(np.linalg.norm(middles - centre, axis=1) < reach + 600):
                    if meet(corners, slabs[i]):
                        return "on a sidewalk"
                if road_distance(corners[:, 0], corners[:, 1]).min() < 16:
                    return "on a road"
            return None

        return Dresser(known, shape, rng, outside, lift, rejected)

    def keep(n, spot, pad, d):
        group, sx, sy, turn = spot
        for i, (edid, x, y, z, rot) in enumerate(d.out):
            dx, dy = ruins.turned(x, y, turn)
            r = {"id": "b:%d_%d.%d_%d" % (n, len(added) + i, round(sx), round(sy)), "base": forms[edid],
                 "pos": [round(sx + dx, 1), round(sy + dy, 1), round(pad + z - d.shape.ground, 1)],
                 "rot": ruins.turned_rotation(rot, turn), "scale": 1.0, "source": "ruin"}
            added.append(r)
            o = standing(r)
            if o:
                obstacles.append((r["id"], o))
                if o[1] - ground(*r["pos"][:2]) < 100:
                    mine.append(o[0])

    # The pump first, while the walls are still bare: at most one in a town, and not in every town.
    rng = random.Random("pump %d" % seed)
    pumped, kept = False, {}
    parts = next((g["pump"] for g, *_ in stores if g.get("pump")), None)
    if parts and rng.random() < PUMP_CHANCE:
        for n in rng.sample(range(len(stores)), len(stores)):
            if stores[n][0]["kind"] != "shop":
                continue
            d = dresser(n, stores[n], pads[n], rng)
            if d.pump(parts):
                keep(n, stores[n], pads[n], d)
                kept[n] = d.taken
                pumped = True
                break
    for n, spot in enumerate(stores):
        group = spot[0]
        if group["kind"] == "gas":          # the game's own yard is full enough
            continue
        d = dresser(n, spot, pads[n], random.Random("greebles %d %d %s" % (seed, n, group["name"])))
        d.taken = list(kept.get(n, []))
        dress(d, group["name"], group["kind"])
        keep(n, spot, pads[n], d)

    # Brush and fallen wood give way to what was set down.
    drop = []
    for r in refs:
        if brush(r) and by_form.get(r["base"]):
            b = by_form[r["base"]]["bounds"]
            radius = min(max(b[3] - b[0], b[4] - b[1]) / 2 * r.get("scale", 1.0), 150)
            x, y = r["pos"][:2]
            square = rect(x, y, 0.0, radius, radius)
            if any(np.linalg.norm(m.mean(0) - (x, y)) < 500 and meet(square, m) for m in mine):
                drop.append(r["id"])
    return added, drop, rejected, len(added), pumped
