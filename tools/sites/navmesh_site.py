"""Outdoor navmesh for a site: one mesh per cell that follows the ground, linked across cell borders,
with holes where something solid stands. The byte layout is the killhouse's (tools/killhouse/navmesh.py).

No cover edges and no preferred paths yet, so enemies walk here but do not take cover by themselves.
"""
import math
import os
import struct
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "killhouse"))

import navmesh  # noqa: E402

CELL = 4096
QUADS = 16              # per cell side: a point every 256 units
NO_HEIGHT = 3.4028234663852886e38
NAVI = 0x000FF1         # the game's one navmesh index; a plugin adds its own lines to it
STEEP = 1.0             # rise over run past which nobody walks
KEEP_OFF = 32
EXTERNAL_EDGE = (1, 2, 4)


def footprints(refs, known, ground):
    """[(x, y, cos, sin, x0, y0, x1, y1)] of what nobody can walk through, in each thing's own frame."""
    out = []
    for r in refs:
        base = known[r["base"]]
        model, kind = base.get("model", "").lower(), base.get("type")
        if kind == "NPC_" or "plants" in model or "grass" in model or "markers" in model or "road" in model:
            continue
        x, y, z = r["pos"]
        s = r.get("scale", 1.0)
        x0, y0, z0, x1, y1, z1 = (v * s for v in base["bounds"])
        floor = float(ground(x, y))
        if z + z1 < floor + 48 or z + z0 > floor + 150:    # low enough to step over, or overhead
            continue
        if "tree" in model and "stump" not in model and "fallen" not in model and "log" not in model:
            x0 = y0 = -48.0                                 # the trunk, not the branches
            x1 = y1 = 48.0
        turn = r["rot"][2]
        out.append((x, y, math.cos(turn), math.sin(turn), x0 - KEEP_OFF, y0 - KEEP_OFF, x1 + KEEP_OFF, y1 + KEEP_OFF))
    return out


def blocked(found, x, y):
    for ox, oy, c, s, x0, y0, x1, y1 in found:
        dx, dy = x - ox, y - oy
        u, v = dx * c - dy * s, dx * s + dy * c          # headings turn clockwise
        if x0 <= u <= x1 and y0 <= v <= y1:
            return True
    return False


def build(cells, ground, refs, known, new):
    """cells: [(x, y)]. Returns {cell: (form, mesh)} with the links between cells filled in."""
    solid = footprints(refs, known, ground)
    step = CELL / QUADS
    buckets = {}
    for f in solid:
        reach = max(map(abs, f[4:])) * 1.5
        for i in range(int((f[0] - reach) // CELL), int((f[0] + reach) // CELL) + 1):
            for j in range(int((f[1] - reach) // CELL), int((f[1] + reach) // CELL) + 1):
                buckets.setdefault((i, j), []).append(f)

    meshes = {}
    for cell in cells:
        cx, cy = cell
        near = buckets.get(cell, [])
        at, verts, tris = {}, [], []

        def vertex(i, j):
            if (i, j) not in at:
                x, y = cx * CELL + i * step, cy * CELL + j * step
                at[i, j] = len(verts)
                verts.append((float(x), float(y), float(ground(x, y))))
            return at[i, j]

        for j in range(QUADS):
            for i in range(QUADS):
                for corners in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))):
                    pts = [(cx * CELL + a * step, cy * CELL + b * step) for a, b in corners]
                    z = [float(ground(*p)) for p in pts]
                    middle = (sum(p[0] for p in pts) / 3, sum(p[1] for p in pts) / 3)
                    spots = [middle] + [((pts[k][0] + pts[k - 1][0]) / 2, (pts[k][1] + pts[k - 1][1]) / 2)
                                        for k in range(3)]
                    if max(abs(z[k] - z[k - 1]) for k in range(3)) > STEEP * step:
                        continue
                    if any(blocked(near, *p) for p in spots):
                        continue
                    tris.append([vertex(*c) for c in corners])
        if tris:
            meshes[cell] = {"form": new(), "vertices": verts, "tris": tris}

    edges = {}          # (from, to) in world x, y -> (cell, triangle, edge)
    for cell, m in meshes.items():
        for t, tri in enumerate(m["tris"]):
            for k in range(3):
                a, b = m["vertices"][tri[k]][:2], m["vertices"][tri[(k + 1) % 3]][:2]
                edges[a, b] = cell, t, k

    out = {}
    for cell, m in meshes.items():
        links, triangles, neighbours = [], [], []
        for t, tri in enumerate(m["tris"]):
            join, flags = [-1, -1, -1], navmesh.FOUND
            for k in range(3):
                a, b = m["vertices"][tri[k]][:2], m["vertices"][tri[(k + 1) % 3]][:2]
                other = edges.get((b, a))
                if not other:
                    continue
                if other[0] == cell:
                    join[k] = other[1]
                else:
                    join[k] = len(links)
                    flags |= EXTERNAL_EDGE[k]
                    form = meshes[other[0]]["form"]
                    links.append((0, form, other[1], other[2]))
                    if form not in neighbours:
                        neighbours.append(form)
            triangles.append((*tri, *join, NO_HEIGHT, 0, flags, 0))
        lo = [min(v[k] for v in m["vertices"]) for k in range(3)]
        hi = [max(v[k] for v in m["vertices"]) for k in range(3)]
        div = max(1, min(12, round(math.sqrt(len(triangles) / 6))))
        size = tuple((hi[k] - lo[k]) / div for k in range(2))
        grid = [[] for _ in range(div * div)]
        for i, tri in enumerate(m["tris"]):
            spans = []
            for k in range(2):
                values = [m["vertices"][v][k] for v in tri]
                clamp = lambda v: max(0, min(div - 1, int((v - lo[k]) // size[k])))
                spans.append(range(clamp(min(values)), clamp(max(values)) + 1))
            for row in spans[1]:
                for col in spans[0]:
                    grid[row * div + col].append(i)
        out[cell] = m["form"], {"vertices": m["vertices"], "triangles": triangles, "links": links, "divisor": div,
                                "cell_size": size, "bounds": (*lo, hi[0], hi[1], NO_HEIGHT), "grid": grid,
                                "neighbours": neighbours}
    return out


def nvnm(mesh, world, cell):
    rows = lambda fmt, items: struct.pack("<I", len(items)) + b"".join(struct.pack("<" + fmt, *i) for i in items)
    out = struct.pack("<3Ihh", 15, navmesh.CRC_NAVMESH, world, cell[1], cell[0])
    out += rows("3f", mesh["vertices"]) + rows("3H3hfBHH", mesh["triangles"]) + rows("IIHB", mesh["links"])
    out += rows("HII", []) + rows("HHI", []) + rows("HH", []) + rows("3fHI", [])
    out += struct.pack("<I2f6f", mesh["divisor"], *mesh["cell_size"], *mesh["bounds"])
    for items in mesh["grid"]:
        out += struct.pack("<I%dh" % len(items), len(items), *items)
    return out


def index_line(form, mesh, world, cell):
    """The NVMI line of one mesh in the NAVI record."""
    middle = [sum(v[k] for v in mesh["vertices"]) / len(mesh["vertices"]) for k in range(3)]
    links = mesh["neighbours"]
    return (struct.pack("<II3fII%dI" % len(links), form, 0, *middle, 0, len(links), *links)
            + struct.pack("<IIB", 0, 0, 0) + struct.pack("<IIhh", navmesh.CRC_NAVMESH, world, cell[1], cell[0]))
