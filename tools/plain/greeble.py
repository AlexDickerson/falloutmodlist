"""Industrial clutter on a town's shops: the pipe runs, fuse boxes and air conditioners the game hangs on walls, vents
and ducts on the roofs, machines behind, and the plutonium well pumps of Concord.

Where a piece fits is measured on the shop's own meshes: a wall piece needs a flat stretch of wall as wide and high as
itself, a roof piece something to stand on. Each shop draws its own set from its name.
"""
import math
import random
import struct

import numpy as np

import lod
import ruins
import shortgrass

# Concord's two pumps that are not part of a design: (anchor on the wall, its heading, the game's references).
PUMPS = {
    "covered": ((-62672, 72064), 220, (0x12574A, 0x12574B, 0x12574C, 0x12574D, 0x125749, 0x125745, 0x125746, 0x125752,
                                       0x125753, 0x125754, 0x125747, 0x125748, 0x12574E, 0x12574F, 0x125750, 0x125751,
                                       0x125755)),
    "standing": ((-60908, 74559), 311, (0x125723, 0x125726, 0x125724, 0x12571E, 0x125720, 0x125727, 0x125725,
                                        0x125721, 0x125722)),
}
PUMP_SHOPS = {"tall": "covered", "hardware": "standing"}    # the brick block keeps its own, as in the game
# Wall pieces: (EditorIDs placed together, heading that turns them out of the wall, lowest and highest origin)
RUNS = [(("WallGreeb1x1_0%d" % i,), 0, 20, 200) for i in range(1, 7)]
RUNS += [(("WallGreeb1x2_0%d" % i,), 0, 30, 220) for i in range(1, 5)]
RUNS += [(("WallGreeb2x1_0%d" % i,), 0, -20, 120) for i in range(1, 5)]
UNITS = [(("ACUnit01_Dest",), 0, 230, 380), (("ACUnit02_Dest",), 0, 200, 380), (("Fusebox",), 90, 90, 160),
         (("StandpipePipe0", "StandpipePipe90"), 0, 80, 100)]
ROOF = ["RoofVent01", "RoofVent02", "RoofVent03", "PlayerHouse_HvacUnit01", "BldAddDuctWork01", "PowerGreeb03",
        "PowerGreeb01"]
ROOF_LIFT = {"BldAddDuctWork01": 200}       # its legs reach far under its origin
BEHIND = ["GreebGenerator01", "GreebLarge08", "PowerGreeb04", "PowerGreeb03"]
FLAT = 10           # most a wall piece's stretch of wall may be out of plane
_meshes = {}


def pumps(refs, land):
    """{name: [(EditorID's form, offset from the anchor and height over its ground, rotation)]} with the pump's face
    towards -y."""
    by_form = {r[0]: r for r in refs}
    out = {}
    for name, ((x, y), heading, forms) in PUMPS.items():
        turn, ground = math.radians(heading), land(x, y)
        out[name] = []
        for form in forms:
            r = by_form[form]
            dx, dy = ruins.turned(r[3][0] - x, r[3][1] - y, -turn)
            out[name].append((r[1], (dx, dy, r[3][2] - ground), ruins.turned_rotation(r[4], -turn)))
    return out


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
    h = hits(tris, points, axis)
    some = ~np.isnan(h).all(1)
    out = np.full(len(points), np.nan)
    if some.any():
        out[some] = (np.nanmin if low else np.nanmax)(h[some], axis=1)
    return out


def dress(known, forms, got, ground, name, meshes, pump):
    """[(EditorID, x, y, z, rotation)] to add to a shop's pieces `got`, in the design's frame, whose front is -y."""
    rng = random.Random("greebles " + name)
    solid, taken = [], []          # taken: (lowest, highest) corner of what a piece must not cover
    for r in got:
        model = r[2]
        base = known[r[1]]
        if base["type"] == "DOOR" or "signage" in model or base["edid"].startswith(("Bld02AddWin", "BldAwning",
                                                                                      "Bld01AddDoorFrame", "BldgAddOn")):
            b = ruins.box(base, r)
            taken.append((b[:3], b[3:]))
        if model.startswith(("architecture\\", "scol\\")) and base["type"] != "DOOR":
            solid.append(triangles(base["model"], meshes) * r[5] @ matrix(r[4]).T + r[3])
    solid = np.concatenate(solid)
    edid_of = {known[f]["edid"]: f for f in forms.values()}
    out = []

    def free(low, high):
        return not any(all(low[i] < b[1][i] - 4 and b[0][i] < high[i] - 4 for i in range(3)) for b in taken)

    def bounds(edid, x, y, z, turn):
        b = known[edid_of[edid]]["bounds"]
        c = [ruins.turned(u, v, turn) for u in (b[0], b[3]) for v in (b[1], b[4])]
        return ((x + min(p[0] for p in c), y + min(p[1] for p in c), z + b[2]),
                (x + max(p[0] for p in c), y + max(p[1] for p in c), z + b[5]))

    class Side:
        """A side of the shop, seen so that it faces -y. `heading` is the way out of it: 0 front, 180 back."""

        def __init__(self, heading):
            self.turn = math.radians(heading)
            self.tris = solid @ matrix((0, 0, -self.turn)).T
            v = self.tris.reshape(-1, 3)
            self.x1, self.x2 = v[:, 0].min(), v[:, 0].max()
            # The wall's own depth: what most of the side shows at head height.
            xs, zs = np.meshgrid(np.linspace(self.x1 + 40, self.x2 - 40, 13), ground + np.array([80.0, 180, 420]))
            d = cast(self.tris, np.stack([xs.ravel(), zs.ravel()], 1), 1, True)
            self.depth = float(np.nanmedian(d)) if (~np.isnan(d)).any() else None

        def wall(self, x1, x2, z1, z2):
            """How far out the wall is over a stretch, if it is one flat piece of this side's wall."""
            xs, zs = np.meshgrid(np.linspace(x1, x2, max(3, int((x2 - x1) // 40) + 1)),
                                 np.linspace(z1, z2, max(3, int((z2 - z1) // 40) + 1)))
            d = cast(self.tris, np.stack([xs.ravel(), zs.ravel()], 1), 1, True)
            if np.isnan(d).any() or np.ptp(d) > FLAT or abs(d.min() - self.depth) > 40:
                return None
            return float(d.min())

        def hang(self, pieces, out_of_wall, low, high, tries=60):
            if self.depth is None:
                return False
            boxes = [known[edid_of[e]]["bounds"] for e in pieces]
            h = math.radians(out_of_wall)
            corners = [ruins.turned(u, v, h) for b in boxes for u in (b[0], b[3]) for v in (b[1], b[4])]
            left, right = min(c[0] for c in corners), max(c[0] for c in corners)
            bottom, top = min(b[2] for b in boxes), max(b[5] for b in boxes)
            for _ in range(tries):
                if self.x2 - self.x1 < right - left + 16:
                    return False
                x = rng.uniform(self.x1 + 8 - left, self.x2 - 8 - right)
                z = ground + rng.uniform(low, high)
                z = max(z, ground + 4 - bottom)         # nothing into the pavement
                y = self.wall(x + left, x + right, z + bottom + 4, z + top - 4)
                if y is None:
                    continue
                wx, wy = ruins.turned(x, y - 1, self.turn)
                turn = self.turn + h
                got_boxes = [bounds(e, wx, wy, z, turn) for e in pieces]
                if not all(free(*b) for b in got_boxes):
                    continue
                for e, b in zip(pieces, got_boxes):
                    out.append((e, wx, wy, z, [0.0, 0.0, turn % (2 * math.pi)]))
                    taken.append(b)
                return True
            return False

        def pump(self, parts, tries=80):
            if self.depth is None or self.x2 - self.x1 < 320:
                return False
            for _ in range(tries):
                x = rng.uniform(self.x1 + 140, self.x2 - 140)
                y = self.wall(x - 110, x + 110, ground + 40, ground + 520)
                if y is None:
                    continue
                wx, wy = ruins.turned(x, y - 1, self.turn)
                c = [ruins.turned(u, v, self.turn) for u in (-140, 140) for v in (-290, 0)]
                low = (wx + min(p[0] for p in c), wy + min(p[1] for p in c), ground)
                high = (wx + max(p[0] for p in c), wy + max(p[1] for p in c), ground + 1000)
                if not free(low, high):
                    continue
                taken.append((low, high))
                for base, (px, py, pz), rot in parts:
                    dx, dy = ruins.turned(px, py, self.turn)
                    out.append((known[base]["edid"], wx + dx, wy + dy, ground + pz,
                                ruins.turned_rotation(rot, self.turn)))
                return True
            return False

    front, back = Side(0), Side(180)
    sides = [Side(90), Side(270)]
    if name in PUMP_SHOPS:
        if not any(s.pump(pump[PUMP_SHOPS[name]]) for s in [front] + rng.sample(sides, 2) + [back]):
            print("no wall for the pump of", name)

    def hang(side, pool, count):
        order = rng.sample(pool, len(pool))
        for piece in order:
            if not count:
                return
            count -= side.hang(*piece)

    hang(front, RUNS, rng.choice((1, 2, 2)))
    hang(front, UNITS, rng.choice((1, 2, 3)))
    hang(back, RUNS, rng.choice((1, 2)))
    hang(back, UNITS, 1)
    for side in sides:
        hang(side, RUNS + UNITS, rng.choice((1, 2)))

    # Vents and ducts near the front edge of the roof, where the street sees them.
    wanted = rng.randint(2, 4)
    v = solid.reshape(-1, 3)
    pool = rng.sample(ROOF, len(ROOF))
    for edid in pool:
        if not wanted:
            break
        b = known[edid_of[edid]]["bounds"]
        for _ in range(40):
            turn = rng.choice((0, 1, 2, 3)) * math.pi / 2
            x = rng.uniform(v[:, 0].min() + 80, v[:, 0].max() - 80)
            y = front.depth + rng.uniform(70, 300) if front.depth is not None else 0.0
            pts = np.array([(x + dx, y + dy) for dx in (-40, 0, 40) for dy in (-40, 0, 40)])
            top = cast(solid, pts, 2, False)
            if np.isnan(top).any() or np.ptp(top) > 40 or top.min() - ground < 230:
                continue
            z = float(top.min()) - 3 + ROOF_LIFT.get(edid, 0)
            box = bounds(edid, x, y, z, turn)
            if free(*box):
                out.append((edid, x, y, z, [0.0, 0.0, turn]))
                taken.append(box)
                wanted -= 1
                break

    # A machine against the back wall.
    if back.depth is not None:
        edid = rng.choice(BEHIND)
        b = known[edid_of[edid]]["bounds"]
        for _ in range(40):
            x = rng.uniform(back.x1 - b[0], back.x2 - b[3]) if back.x2 - back.x1 > b[3] - b[0] else 0.0
            wx, wy = ruins.turned(x, back.depth - b[4] - 6, back.turn)
            box = bounds(edid, wx, wy, ground - 3, back.turn)
            if free(*box):
                out.append((edid, wx, wy, ground - 3, [0.0, 0.0, back.turn]))
                taken.append(box)
                break
    return out
