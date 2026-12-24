"""Build a Fallout 4 navmesh for a flat floor with box-shaped obstacles.

The byte layout and the meaning of the cover bits were worked out from the 780 indoor
navmeshes in Fallout4.esm; `parse` reads all of them. Everything is on whole units, so
the geometry tests are exact.
"""
import math
import struct
from collections import defaultdict

CRC_NAVMESH = 0xA5E9A03C
TALL = 31                   # cover height is stored in steps of 8 units, 31 = 248 or more
FOUND, NO_LINK = 0x800, -1
START, LEAN_START, LEAN_END = 1 << 31, 1 << 14, 1 << 17
NARROW_END, NARROW_START = 1 << 20, 1 << 21
NARROW = 48                 # at a corner of a short edge vanilla sets one more bit


# ---------------------------------------------------------------- the binary format

def parse(blob):
    pos, out = 0, {}

    def take(fmt):
        nonlocal pos
        v = struct.unpack_from("<" + fmt, blob, pos)
        pos += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    rows = lambda fmt: [take(fmt) for _ in range(take("I"))]
    out["version"], out["crc"], out["world"], out["cell"] = take("4I")
    out["vertices"] = rows("3f")
    out["triangles"] = rows("3H3hfBHH")
    out["links"], out["doors"] = rows("IIHB"), rows("HII")
    out["cover"], out["cover_edges"] = rows("HHI"), rows("HH")
    out["waypoints"] = rows("3fHI")
    out["divisor"], out["cell_size"], out["bounds"] = take("I"), take("2f"), take("6f")
    out["grid"] = [[take("h") for _ in range(take("I"))] for _ in range(out["divisor"] ** 2)]
    assert pos == len(blob)
    return out


def write(mesh, cell):
    rows = lambda fmt, items: struct.pack("<I", len(items)) + b"".join(struct.pack("<" + fmt, *i) for i in items)
    out = struct.pack("<4I", 15, CRC_NAVMESH, 0, cell)
    out += rows("3f", mesh["vertices"]) + rows("3H3hfBHH", mesh["triangles"]) + rows("IIHB", []) + rows("HII", [])
    out += rows("HHI", mesh["cover"]) + rows("HH", mesh["cover_edges"]) + rows("3fHI", mesh["waypoints"])
    out += struct.pack("<I2f6f", mesh["divisor"], *mesh["cell_size"], *mesh["bounds"])
    for items in mesh["grid"]:
        out += struct.pack(f"<I{len(items)}h", len(items), *items)
    return out


# ---------------------------------------------------------------- geometry

def side(a, b, c):
    """Above 0 when a, b, c turn left."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def in_circle(a, b, c, p):
    """p strictly inside the circle through a, b, c, given counterclockwise."""
    ax, ay, bx, by, cx, cy = a[0] - p[0], a[1] - p[1], b[0] - p[0], b[1] - p[1], c[0] - p[0], c[1] - p[1]
    return ((ax * ax + ay * ay) * (bx * cy - cx * by) - (bx * bx + by * by) * (ax * cy - cx * ay)
            + (cx * cx + cy * cy) * (ax * by - bx * ay)) > 0


def delaunay(points):
    """Bowyer-Watson. Returns counterclockwise triples of indexes."""
    n = len(points)
    big = 40 * max(max(abs(x), abs(y)) for x, y in points)
    pts = list(points) + [(-big, -big), (big, -big), (0, big)]
    owner, tris = {}, set()                 # owner: directed edge -> triangle

    def add(t):
        tris.add(t)
        for i in range(3):
            owner[t[i], t[(i + 1) % 3]] = t

    def drop(t):
        tris.remove(t)
        for i in range(3):
            del owner[t[i], t[(i + 1) % 3]]

    add((n, n + 1, n + 2))
    last = (n, n + 1, n + 2)
    for i in sorted(range(n), key=lambda k: (points[k][0] // 256, points[k][1])):
        p, t = pts[i], last
        while True:                         # walk to the triangle that holds p
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if side(pts[a], pts[b], p) < 0:
                    t = owner[b, a]
                    break
            else:
                break
        bad, stack = {t}, [t]
        while stack:
            t = stack.pop()
            for k in range(3):
                o = owner.get((t[(k + 1) % 3], t[k]))
                if o and o not in bad and in_circle(*(pts[v] for v in o), p):
                    bad.add(o)
                    stack.append(o)
        # A new point can lie on an edge of the hole; take in the triangle behind it.
        grow = True
        while grow:
            grow = False
            rim = [(t[k], t[(k + 1) % 3]) for t in bad for k in range(3)
                   if owner.get((t[(k + 1) % 3], t[k])) not in bad]
            for a, b in rim:
                if side(pts[a], pts[b], p) <= 0:
                    bad.add(owner[b, a])
                    grow = True
                    break
        for t in bad:
            drop(t)
        for a, b in rim:
            last = (a, b, i)
            add(last)
    return [t for t in tris if max(t) < n]


def split(a, b, step):
    """Points on the axis-aligned line from a towards b, without b."""
    length = abs(b[0] - a[0]) + abs(b[1] - a[1])
    n = max(1, math.ceil(length / step))
    return [(a[0] + (b[0] - a[0]) * i // n, a[1] + (b[1] - a[1]) * i // n) for i in range(n)]


def outline(area, blocked):
    """Edges of the free floor, floor on the left. Returns [(a, b, obstacle height)]."""
    xs = sorted({area[0], area[2]} | {min(max(v, area[0]), area[2]) for b in blocked for v in (b[0], b[2])})
    ys = sorted({area[1], area[3]} | {min(max(v, area[1]), area[3]) for b in blocked for v in (b[1], b[3])})
    height = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            x, y = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            hit = [b[4] for b in blocked if b[0] < x < b[2] and b[1] < y < b[3]]
            if hit:
                height[i, j] = max(hit)
    inside = lambda i, j: 0 <= i < len(xs) - 1 and 0 <= j < len(ys) - 1 and (i, j) not in height
    wall = lambda i, j: height.get((i, j), 512)
    edges = {}
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            if inside(i, j):
                a, b, c, d = (xs[i], ys[j]), (xs[i + 1], ys[j]), (xs[i + 1], ys[j + 1]), (xs[i], ys[j + 1])
                for p, q, n in ((a, b, (i, j - 1)), (b, c, (i + 1, j)), (c, d, (i, j + 1)), (d, a, (i - 1, j))):
                    if not inside(*n):
                        assert p not in edges, f"two obstacles touch at a corner near {p}"
                        edges[p] = (q, wall(*n))
    loops = []
    while edges:
        start = p = min(edges)
        loop = []
        while p in edges:
            q, h = edges.pop(p)
            if loop and side(loop[-1][0], loop[-1][1], q) == 0 and loop[-1][2] == h:
                loop[-1] = (loop[-1][0], q, h)
            else:
                loop.append((p, q, h))
            p = q
        assert p == start
        if len(loop) > 1 and loop[0][2] == loop[-1][2] and side(loop[-1][0], loop[-1][1], loop[0][1]) == 0:
            loop[0] = (loop.pop()[0], loop[0][1], loop[0][2])
        loops.append(loop)
    return loops, lambda x, y: area[0] < x < area[2] and area[1] < y < area[3] and not any(
        b[0] < x < b[2] and b[1] < y < b[3] for b in blocked)


def build(area, blocked, waypoints=(), ceiling=512.0, edge=160, grid=192, margin=80):
    """area: (x0, y0, x1, y1). blocked: [(x0, y0, x1, y1, height)], already grown by the
    distance that actors keep. All whole numbers."""
    loops, free = outline(area, blocked)
    rims = [[(p, h) for a, b, h in loop for p in split(a, b, edge)] for loop in loops]
    lines = [(a, b) for loop in loops for a, b, _ in loop]

    def clear(x, y):
        for a, b in lines:
            dx = max(min(a[0], b[0]) - x, 0, x - max(a[0], b[0]))
            dy = max(min(a[1], b[1]) - y, 0, y - max(a[1], b[1]))
            if dx * dx + dy * dy < margin * margin:
                return False
        return True

    middle = [(area[0] + grid * i + grid // 2 * (j % 2), area[1] + grid * j)
              for i in range((area[2] - area[0]) // grid + 1) for j in range((area[3] - area[1]) // grid + 1)]
    middle = [p for p in middle if free(*p) and clear(*p)]
    while True:
        points = [p for rim in rims for p, _ in rim] + middle
        at = {p: i for i, p in enumerate(points)}
        assert len(at) == len(points)
        tris = delaunay(points)
        known = {(t[k], t[(k + 1) % 3]) for t in tris for k in range(3)}
        missed = False
        for rim in rims:                # halve outline edges that the triangles cut across
            for i in reversed(range(len(rim))):
                (a, h), b = rim[i], rim[(i + 1) % len(rim)][0]
                if (at[a], at[b]) not in known:
                    rim.insert(i + 1, (((a[0] + b[0]) // 2, (a[1] + b[1]) // 2), h))
                    missed = True
        if not missed:
            break
    tris = [t for t in tris if free(sum(points[v][0] for v in t) / 3, sum(points[v][1] for v in t) / 3)]
    tris.sort(key=lambda t: (min(points[v][0] for v in t) // 512, min(points[v][1] for v in t)))
    owner = {(t[k], t[(k + 1) % 3]): (i, k) for i, t in enumerate(tris) for k in range(3)}

    # Cover runs along each outline with the obstacle on its left, so against the triangles.
    cover, cover_edges, flags = [], [], defaultdict(int)
    for rim in rims:
        n = len(rim)
        back = [(rim[(i + 1) % n][0], rim[i][0], rim[i][1]) for i in reversed(range(n))]
        first = len(cover)
        for i, (a, b, h) in enumerate(back):
            before, after = back[i - 1], back[(i + 1) % n]
            code = lambda v: min(TALL, max(1, int(v / 8)))
            data = code(h) << 3 | min(7, max(1, int(before[2] / 32))) << 8 | min(7, max(1, int(after[2] / 32))) << 11
            narrow = math.dist(a, b) < NARROW
            if side(before[0], a, b) > 0:
                data |= LEAN_START | (NARROW_START if narrow else 0)
            if side(a, b, after[1]) > 0:
                data |= LEAN_END | (NARROW_END if narrow else 0)
            if len(cover) == first:
                data |= START
            t, k = owner[at[b], at[a]]
            cover_edges.append((t << 2 | k, len(cover)))
            flags[t] |= 1 << k
            cover.append((at[a], at[b], data))

    link = lambda t, k: owner.get((t[(k + 1) % 3], t[k]), (NO_LINK,))[0]
    triangles = [(*t, *(link(t, k) for k in range(3)), ceiling, 0, FOUND, flags[i]) for i, t in enumerate(tris)]

    x0, y0, x1, y1 = (f(p[k] for p in points) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1)))
    div = max(1, min(12, round(math.sqrt(len(tris) / 6))))
    size = ((x1 - x0) / div, (y1 - y0) / div)
    cells = [[] for _ in range(div * div)]
    for i, t in enumerate(tris):
        bx, by = [points[v][0] for v in t], [points[v][1] for v in t]
        lo = lambda v, base, s: max(0, min(div - 1, math.floor((v - base) / s)))
        for row in range(lo(min(by), y0, size[1]), lo(max(by), y0, size[1]) + 1):
            for col in range(lo(min(bx), x0, size[0]), lo(max(bx), x0, size[0]) + 1):
                cells[row * div + col].append(i)
    mesh = dict(vertices=[(float(x), float(y), 0.0) for x, y in points], triangles=triangles, cover=cover,
                cover_edges=cover_edges, divisor=div, cell_size=size, bounds=(x0, y0, 0.0, x1, y1, ceiling), grid=cells)
    mesh["waypoints"] = [(float(x), float(y), 0.0, find(mesh, x, y), 0) for x, y in waypoints]
    return mesh


def find(mesh, x, y):
    """The triangle under a point."""
    for i, t in enumerate(mesh["triangles"]):
        a, b, c = (mesh["vertices"][v] for v in t[:3])
        if min(side(a, b, (x, y)), side(b, c, (x, y)), side(c, a, (x, y))) >= 0:
            return i
    raise ValueError(f"({x}, {y}) is off the navmesh")
