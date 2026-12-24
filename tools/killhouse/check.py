"""Re-read a built IronManKillhouse.esp and check records, paths and sight lines.

python check.py --data "<folder with Fallout4.esm>" --out ready [--map plan.svg]
"""
import argparse
import math
import os
import struct
import sys
from collections import Counter

import build
import layout
import navmesh
from build import esp, units

METER = 70.0                # game units
ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--map", help="also draw the floor plan as an SVG")
a = ap.parse_args()
problems = []


def need(ok, text):
    if not ok:
        problems.append(text)


# ---------------------------------------------------------------- records
base = esp.Plugin(os.path.join(a.data, "Fallout4.esm"), "Fallout4.esm")
known, size_of = {}, {}
for r in base.records(("STAT", "DOOR", "LIGH", "NPC_", "PACK", "LGTM", "RACE", "ACTI")):
    if r[0] != "GRUP":
        known[r[1]] = r[0]
        if r[0] in ("STAT", "DOOR"):
            f = dict(esp.subs(base.data(*r[2:])))
            if "OBND" in f:
                size_of[r[1]] = struct.unpack("<6h", f["OBND"])
p = esp.Plugin(os.path.join(a.out, build.NAME), build.NAME)
need(p.light and p.masters == ["fallout4.esm"], "should be light with only Fallout4.esm as master")


def tree(pos, end):
    n = 0
    while pos < end:
        size = struct.unpack_from("<I", p.buf, pos + 4)[0]
        n += 1
        if p.buf[pos:pos + 4] == b"GRUP":
            n += tree(pos + 24, pos + size)
            pos += size
        else:
            pos += 24 + size
    need(pos == end, "group sizes do not add up")
    return n


start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
need(tree(start, len(p.buf)) == struct.unpack_from("<I", p.buf, 34)[0], "header record count is wrong")
recs, refs, cell, mesh = {}, {}, None, None
for sig, pos, size in p.groups():
    where = None
    for r in p.walk(pos + 24, pos + size):
        if r[0] == "GRUP":
            where = (r[1], r[2])
            continue
        need(r[1] not in recs, f"ID used twice: {r[1]:08X}")
        fields = list(esp.subs(p.data(*r[2:])))
        recs[r[1]] = (r[0], dict(fields))
        need(r[1] >> 24 == 0 or 0x800 <= r[1] & 0xFFFFFF <= 0xFFF, f"ID out of range: {r[1]:08X}")
        if r[0] in ("REFR", "ACHR"):
            f = dict(fields)
            refs[r[1]] = (struct.unpack("<I", f["NAME"])[0], struct.unpack("<6f", f["DATA"]), r[2], where)
            need((where[1] == 8) == bool(r[2] & 0x400), f"{r[1]:08X} is in the wrong group for its persistence")
        elif r[0] == "NAVM":
            mesh = navmesh.parse(dict(fields)["NVNM"])
            mesh_id = r[1]
for form, (b, *_) in refs.items():
    need(b in known or b in recs, f"{form:08X} places something that doesn't exist")
cell = next(f for f, (s, d) in recs.items() if s == "CELL" and f >> 24)
need(mesh["cell"] == cell and mesh["crc"] == navmesh.CRC_NAVMESH, "navmesh names the wrong cell")
info = recs[build.NAVI][1]
need(len(info["NVMI"]) == 49 and struct.unpack_from("<I", info["NVMI"])[0] == mesh_id
     and struct.unpack_from("<I", info["NVMI"], 45)[0] == cell, "the navmesh index entry is wrong")


def properties(vmad):
    """[(script, {property: value})], objects as form IDs."""
    pos, out = 6, []

    def take(fmt):
        nonlocal pos
        v = struct.unpack_from("<" + fmt, vmad, pos)
        pos += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def text():
        nonlocal pos
        n = take("H")
        pos += n
        return vmad[pos - n:pos].decode()

    for _ in range(struct.unpack_from("<H", vmad, 4)[0]):
        name, _, n = text(), take("B"), take("H")
        props = {}
        for _ in range(n):
            key, kind, _ = text(), take("B"), take("B")
            props[key] = {1: lambda: take("HhI")[2], 3: lambda: take("i"),
                          11: lambda: [take("HhI")[2] for _ in range(take("I"))]}[kind]()
        out.append((name, props))
    need(pos == len(vmad), "script data has the wrong length")
    return out


hub = {}
for form, (sig, f) in recs.items():
    if sig == "ACTI":
        for name, props in properties(f["VMAD"]):
            need(os.path.exists(os.path.join(a.out, "Scripts", name + ".pex")), f"{name}.pex is missing")
            for v in props.values():
                for ref in v if isinstance(v, list) else [v] if v > 0xFFFF else []:
                    need(ref in refs and refs[ref][2] & 0x400, f"{name} uses {ref:08X}, which isn't a persistent reference")
            if name == "IronManKillhouse":
                hub = props
    elif sig == "NPC_":
        links = {f["TPLT"]} | {f["TPTA"][i:i + 4] for i in range(0, 52, 4)} - {bytes(4)}
        need(all(known.get(struct.unpack("<I", x)[0]) == "NPC_" for x in links), "enemy template is missing")
        need(known.get(struct.unpack("<I", f["PKID"])[0]) == "PACK", "enemy package is missing")
need(len(hub.get("Raiders", [])) == len(hub.get("Gunners", [])) == len(layout.SPOTS), "enemy lists have the wrong length")

# ---------------------------------------------------------------- solid boxes, taken from the placed pieces
gap = {b: half for b, half in build.OPENINGS.values()}
solid = []
for form, (b, (x, y, z, _, _, turn), _, (parent, _)) in refs.items():
    if parent != cell or z or b == build.MARKER or b == build.DOOR_LEAF:
        continue
    box = size_of.get(b) or (struct.unpack("<6h", recs[b][1]["OBND"]) if b in recs and recs[b][0] == "ACTI" else None)
    if not box or box[5] < 30 or b == build.HALL_WALL:
        continue
    pieces = [(box[0], -gap[b]), (gap[b], box[3])] if b in gap else [(box[0], box[3])]
    c, s = round(math.cos(turn)), round(math.sin(turn))
    for lx0, lx1 in pieces:
        q = [(x + u * c + v * s, y - u * s + v * c) for u in (lx0, lx1) for v in (box[1], box[4])]
        solid.append((min(i[0] for i in q), min(i[1] for i in q), max(i[0] for i in q), max(i[1] for i in q), box[5]))

# ---------------------------------------------------------------- navmesh
V, T = mesh["vertices"], mesh["triangles"]
corners = [[V[v] for v in t[:3]] for t in T]
area = lambda c: navmesh.side(*c) / 2
need(all(area(c) > 0 for c in corners), "some triangles face down")
for i, t in enumerate(T):
    for k in range(3):
        if t[3 + k] >= 0:
            o = T[t[3 + k]]
            need(i in o[3:6] and {t[k], t[(k + 1) % 3]} <= set(o[:3]), f"triangle {i} is linked wrongly")
seen, stack = {0}, [0]
while stack:
    for o in T[stack.pop()][3:6]:
        if o >= 0 and o not in seen:
            seen.add(o)
            stack.append(o)
need(len(seen) == len(T), f"the navmesh falls apart: {len(T) - len(seen)} of {len(T)} triangles can't be reached")


def overlap(c, b):
    """Area of a triangle inside a box."""
    poly = [(q[0], q[1]) for q in c]
    for axis, limit, sign in ((0, b[0], 1), (0, b[2], -1), (1, b[1], 1), (1, b[3], -1)):
        out = []
        for i, q in enumerate(poly):
            r = poly[i - 1]
            dq, dr = (q[axis] - limit) * sign, (r[axis] - limit) * sign
            if (dq > 0) != (dr > 0):
                f = dr / (dr - dq)
                out.append((r[0] + (q[0] - r[0]) * f, r[1] + (q[1] - r[1]) * f))
            if dq > 0:
                out.append(q)
        poly = out
    return abs(sum(poly[i - 1][0] * q[1] - q[0] * poly[i - 1][1] for i, q in enumerate(poly))) / 2


worst = max(overlap(c, b) for c in corners for b in solid
            if min(q[0] for q in c) < b[2] and max(q[0] for q in c) > b[0] and min(q[1] for q in c) < b[3] and max(q[1] for q in c) > b[1])
need(worst < 1, f"the navmesh runs through something solid ({worst:.0f} square units)")
edges = {(e >> 2, e & 3): c for e, c in mesh["cover_edges"]}
need(len(edges) == len(mesh["cover"]), "cover edges are listed twice")
for i, t in enumerate(T):
    for k in range(3):
        need((t[3 + k] < 0) == ((i, k) in edges) == bool(t[9] >> k & 1), f"cover flag wrong on triangle {i}")
for (i, k), c in edges.items():
    need((T[i][k], T[i][(k + 1) % 3]) == (mesh["cover"][c][1], mesh["cover"][c][0]), f"cover edge {c} is on the wrong edge")
    # Something at least that high must stand right behind the edge.
    (x0, y0, _), (x1, y1, _) = V[T[i][k]], V[T[i][(k + 1) % 3]]
    n = math.dist((x0, y0), (x1, y1))
    high = 0
    for depth in (12, 20):              # the mesh stops up to 16 units short at the ends of walls
        bx, by = (x0 + x1) / 2 + (y1 - y0) / n * depth, (y0 + y1) / 2 - (x1 - x0) / n * depth
        inside = 0 < bx < units(layout.HALL[0]) and 0 < by < units(layout.HALL[1])
        high = high or max([b[4] for b in solid if b[0] - 1 <= bx <= b[2] + 1 and b[1] - 1 <= by <= b[3] + 1]
                           + [0 if inside else 512])
    need(abs(min(31, int(high / 8)) - (mesh["cover"][c][2] >> 3 & 31)) <= 1, f"cover edge {c} at {x0:.0f},{y0:.0f} to {x1:.0f},{y1:.0f}: found {high}, stored {(mesh['cover'][c][2] >> 3 & 31) * 8}")


# ---------------------------------------------------------------- distances and sight lines
def sees(a, b, eye=60):
    """No box at least `eye` high crosses the straight line. Doors count as open."""
    for x0, y0, x1, y1, h in solid:
        if h < eye:
            continue
        lo, hi = 0.0, 1.0
        for s, d, m, n in ((a[0], b[0] - a[0], x0, x1), (a[1], b[1] - a[1], y0, y1)):
            if d == 0:
                if not m < s < n:
                    break
            else:
                u, v = sorted(((m - s) / d, (n - s) / d))
                lo, hi = max(lo, u), min(hi, v)
        else:
            if lo < hi:
                return False
    return True


arrival = next(q[1] for q in refs.values() if q[0] == build.MARKER and q[3][0] == cell)
door = (units(layout.HOUSE_DOOR[0]), units(layout.HOUSE_DOOR[1]))
for group in ("Raiders", "Gunners"):
    spots = [refs[f][1] for f in hub[group]]
    for s in spots + [arrival]:
        navmesh.find(mesh, s[0], s[1])
    need(all(refs[f][2] & 0x800 for f in hub[group]), "enemies should start switched off")
    need(not any(sees(arrival, s, 100) for s in spots), "an enemy can see the control room")
    house, outpost = spots[:hub["InHouse"]], spots[hub["InHouse"]:]
    spotter, allies = house[0], house[1:]
    need(not any(sees(spotter, s, 100) for s in allies), "an ally sees the spotter")
    need(not any(sees(door, s, 100) for s in allies), "an ally sees the spotter's door")
    need(not any(sees(o, h, 100) for o in outpost for h in house), "the outpost sees the house")
    if group == "Raiders":
        print("spotter to allies: " + ", ".join(f"{math.dist(spotter[:2], s[:2]) / METER:.0f} m" for s in allies))
        print(f"nearest outpost enemy to anyone in the house: {min(math.dist(o[:2], h[:2]) for o in outpost for h in house) / METER:.0f} m")
longest = max((math.dist(p1, p2), p1, p2) for y in range(units(9) + 40, units(11) - 30, 16)
              for p1, p2 in [((units(4) + 40, y), (x, y)) for x in range(units(20), units(44) - 20, 32)] if sees(p1, p2))
print(f"longest view down the corridor, standing: {longest[0] / METER:.0f} m")
print(f"{len(recs)} records, {len(refs)} placed, {len(T)} triangles, {len(mesh['cover'])} cover edges, all reachable: {len(seen) == len(T)}")
heights = Counter((c[2] >> 3 & 31) * 8 for c in mesh["cover"])
print("cover edges by height:", ", ".join(f"{h}: {n}" for h, n in sorted(heights.items())))

if a.map:
    S = 0.2
    W, H = units(layout.HALL[0]), units(layout.HALL[1])
    P = lambda x, y: (round(x * S + 10, 1), round((H - y) * S + 10, 1))
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * S + 20:.0f}" height="{H * S + 20:.0f}" font-family="sans-serif">',
           '<rect width="100%" height="100%" fill="#fff"/>']
    for c in corners:
        svg.append('<polygon fill="#e9f1ec" stroke="#b9cfc2" stroke-width=".5" points="%s"/>' % " ".join("%s,%s" % P(q[0], q[1]) for q in c))
    for b in solid:
        x, y = P(b[0], b[3])
        svg.append(f'<rect x="{x}" y="{y}" width="{(b[2] - b[0]) * S:.1f}" height="{(b[3] - b[1]) * S:.1f}" fill="{"#333" if b[4] > 200 else "#b0763a"}"/>')
    svg.append(f'<rect x="10" y="10" width="{W * S}" height="{H * S}" fill="none" stroke="#333" stroke-width="4"/>')
    for f in hub["Raiders"]:
        s = refs[f][1]
        x, y = P(s[0], s[1])
        svg.append(f'<circle cx="{x}" cy="{y}" r="7" fill="#c62828"/><line x1="{x}" y1="{y}" x2="{x + 16 * math.sin(s[5]):.1f}" y2="{y - 16 * math.cos(s[5]):.1f}" stroke="#c62828" stroke-width="3"/>')
    x, y = P(arrival[0], arrival[1])
    svg.append(f'<circle cx="{x}" cy="{y}" r="8" fill="#1565c0"/>')
    for t, mx, my in layout.LABELS:
        x, y = P(units(mx), units(my))
        svg.append(f'<text x="{x}" y="{y}" font-size="17" font-weight="bold" text-anchor="middle" stroke="#fff" stroke-width="4" paint-order="stroke" fill="#111">{t}</text>')
    with open(a.map, "w") as f:
        f.write("\n".join(svg) + "\n</svg>\n")

print("\n".join(problems[:25]) or "OK")
sys.exit(bool(problems))
