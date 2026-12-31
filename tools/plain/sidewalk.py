"""A town's sidewalks: curb along every street in a town zone, round corners at the junctions, and paving from the
curb out to whatever stands beside the road, so that no strip of dirt is left between road and shop fronts.

Laid out on the flat street grid and carried along the town's curve like the roads (curve.py). The pieces are straight
ones with their collision; on a curve they overlap a little instead of being bent.
"""
import math
import random

import numpy as np

import ruins

CURB = 270                  # road middle to the curb's face: over the road's dirt skirt
ROW = CURB + 168            # the curb piece is 168 deep; paving starts here
CORNER = ROW                # streets meeting: straight curb stops this far from the other's middle
MAIN = ROW + 256            # the main street is paved at least this far, past every shop front
MOST = ROW + 640            # and no street further than this
LIFT = 12                   # top of the slabs over the level of the roads' ground: just at the shops' floors
BEND_ROOM = 640             # suburb.BEND
# (mesh's length): (EditorID, middle of the mesh from its origin across, depth)
CURBS = {512: "SWCurb4x1Str01", 256: "SWCurb2x1Str01"}
SLABS = {128: {512: "SW4x1Str01"}, 256: {512: "SWflat2x4_01", 256: "SWflat2x2_01"}}
CORNER_PIECE, METER = "SWCurb1x1Cor01", "Parking_Meter_01"


def heading(nx, ny):
    """The game's heading that turns a piece's own +y to (nx, ny)."""
    return math.atan2(nx, ny)


def lay(m, stores):
    """{"refs": [(EditorID, x, y, height over the road level, heading)], "pads": [(x, y, turn, half_w, half_h)]} of
    every town street of a painted map. `stores` are the shops' spots."""
    out, pads = [], []
    if "town" not in m.weight:
        return {"refs": out, "pads": pads}
    rng = random.Random(m.seed + 53)
    bend_nodes = {n for n, w in m.joints.items() if len(w) == 2}
    main_line = None
    if m.main:
        axis = 0 if m.main[0][0][1] == m.main[0][1][1] else 1
        main_line = axis, m.main[0][0][1 - axis]

    def in_town(x, y):
        wx, wy, _ = m.spine.place(x, y)
        return m.has(wx, wy) and m.at(m.weight["town"], wx, wy) > .5

    def put(name, x, y, lift, turn, half=None):
        wx, wy, swung = m.spine.place(x, y)
        out.append((name, wx, wy, lift, turn - swung))
        if half:
            pads.append((wx, wy, turn - swung, *half))

    # The stretches beside each street: (axis, line, side) -> [from, to] along it.
    runs = {}
    for p, q in sorted(m.pieces):
        axis = 0 if p[1] == q[1] else 1
        if not in_town((p[0] + q[0]) / 2, (p[1] + q[1]) / 2):
            continue
        for side in (1, -1):
            way = (0, side) if axis == 0 else (side, 0)
            span = []
            for node, inward in zip((p, q), (1, -1)):
                trim = BEND_ROOM if node in bend_nodes else CORNER if way in m.ways[node] else 0
                span.append(node[axis] + inward * trim)
            if span[1] > span[0]:
                runs.setdefault((axis, p[1 - axis], side), []).append(span)

    def shop_at(x, y):
        wx, wy, _ = m.spine.place(x, y)
        return any(ruins.inside(wx, wy, *spot) <= 0 for spot in stores)

    def tile(names, u0, u1, axis, across):
        """(EditorID, middle along) of pieces covering u0..u1, closer where the outside of a curve stretches them."""
        length = u1 - u0
        long = 512 if 512 in names and length > 384 else min(names)
        step = long
        if axis == getattr(m.spine, "axis", None):      # the tightest the run needs, wherever it curves
            for t in np.arange(u0, u1 + 256, 256):
                x, y = (min(t, u1), across) if axis == 0 else (across, min(t, u1))
                step = min(step, long * long / max(long, m.spine.bend(x, y, long)[1]))
        if length <= long:
            return [(names[long], (u0 + u1) / 2)]
        count = math.ceil((length - long) / step) + 1
        return [(names[long], u0 + long / 2 + i * (length - long) / (count - 1)) for i in range(count)]

    for (axis, line, side), spans in sorted(runs.items()):
        spans.sort()
        joined = [spans[0]]
        for a, b in spans[1:]:
            if a <= joined[-1][1] + 1:
                joined[-1][1] = max(joined[-1][1], b)
            else:
                joined.append([a, b])
        main = (axis, line) == main_line
        turn = heading(0, side) if axis == 0 else heading(side, 0)
        flat = lambda t, d: (t, line + side * d) if axis == 0 else (line + side * d, t)
        count = [0]

        def strip(names, u0, u1, middle, depth, lift=LIFT):
            for name, t in tile(names, u0, u1, axis, flat(u0, middle)[1 - axis]):
                long = next(k for k, v in names.items() if v == name)
                count[0] += 1       # neighbors overlap on curves: never quite in one plane
                put(name, *flat(t, middle), lift + .3 * (count[0] % 2), turn, (long / 2, depth / 2))

        for u0, u1 in joined:
            strip(CURBS, u0, u1, CURB + 104, 168)
            # How far out each short block of the street needs paving.
            blocks = max(1, math.ceil((u1 - u0) / 256))
            edges = np.linspace(u0, u1, blocks + 1)
            need = []
            for a, b in zip(edges, edges[1:]):
                reach = MAIN if main else ROW
                for t in np.linspace(a, b, 3):
                    found = next((d for d in range(ROW, MOST, 32) if shop_at(*flat(t, d))), None)
                    if found is not None:
                        reach = max(reach, min(found + 128, MOST))
                need.append(reach)

            def stretches(beyond):
                start = None
                for i, reach in enumerate(need + [0]):
                    if reach > beyond and start is None:
                        start = i
                    elif reach <= beyond and start is not None:
                        yield float(edges[start]), float(edges[i])
                        start = None

            near = ROW
            if main:
                for a, b in stretches(ROW):
                    strip(SLABS[256], a, b, ROW + 128, 256)
                near = MAIN
            while near < MOST:
                for a, b in stretches(near):
                    strip(SLABS[128], a, b, near + 64, 128)
                near += 128
            if main:                # parking meters at the curb in front of the shops
                t = u0 + 200
                while t < u1 - 100:
                    if rng.random() < .75 and any(shop_at(*flat(t, d)) for d in range(ROW, MAIN + 64, 64)):
                        put(METER, *flat(t, CURB + 40), LIFT, turn)
                    t += rng.choice((320, 384, 512))

    # Round corners where two streets meet, and arcs of curb where one turns.
    for node, ways in sorted(m.joints.items()):
        if not in_town(*node):
            continue
        if len(ways) == 2:
            a, b = sorted(ways)
            centre = (node[0] + BEND_ROOM * (a[0] + b[0]), node[1] + BEND_ROOM * (a[1] + b[1]))
            for radius, way in ((BEND_ROOM + CURB + 104, 1), (BEND_ROOM - CURB - 104, -1)):
                count = math.ceil(radius * math.pi / 2 / 232)
                for i in range(count):
                    t = (i + .5) / count * math.pi / 2
                    dx, dy = (-(b[k] * math.cos(t) + a[k] * math.sin(t)) for k in (0, 1))
                    put(CURBS[256], centre[0] + radius * dx, centre[1] + radius * dy, LIFT + .3 * (i % 2),
                        heading(way * dx, way * dy), (128, 84))
            continue
        for a in sorted(ways):
            for b in sorted(ways):
                if a >= b or a[0] * b[0] + a[1] * b[1]:
                    continue
                corner = (node[0] + CORNER * (a[0] + b[0]), node[1] + CORNER * (a[1] + b[1]))
                # The quarter disc reaches from its origin along its own +x and -y: turn those back to the node.
                for quarter in range(4):
                    h = quarter * math.pi / 2
                    got = {tuple(round(v) for v in ruins.turned(*w, h)) for w in ((1, 0), (0, -1))}
                    if got == {(-a[0], -a[1]), (-b[0], -b[1])}:
                        put(CORNER_PIECE, *corner, LIFT, h)
                        pads.append((*m.spine.place(corner[0] - 84 * (a[0] + b[0]), corner[1] - 84 * (a[1] + b[1]))[:2],
                                     0.0, 84, 84))
    return {"refs": out, "pads": pads}


def spots(pads):
    """The paving as spots like the buildings', for leveling, paint and clearing."""
    return [({"half": (hw, hh)}, x, y, turn) for x, y, turn, hw, hh in pads]
