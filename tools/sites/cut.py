"""Cut a round piece of the Commonwealth into a site folder (see FORMAT.md). Reads Fallout4.esm only.

    python -I cut.py <Fallout4.esm> <site folder> --name "Mayoral Shelter" --center -101204 -15323
"""
import argparse
import json
import math
import os
import struct
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import numpy as np  # noqa: E402

from esm import CELL, STEP, Esm, bases, fields, heights, world  # noqa: E402

DELETED, DISABLED = 0x20, 0x800
MARGIN = 2500           # originals are kept this far past the circle
NEAR_CELLS = 7          # full-detail land this many cells to each side of the middle


def category(base):
    model = base["model"].lower()
    for key, name in (("markers\\", "marker"), ("marker", "marker"), ("landscape\\trees", "tree"),
                      ("landscape\\forest", "tree"), ("landscape\\plants", "clutter"), ("road", "road"),
                      ("rock", "rock"), ("cliff", "rock"), ("vehicles\\", "wreck"), ("fence", "wall"),
                      ("wall", "wall"), ("architecture\\", "building"), ("interiors\\", "building"),
                      ("furniture\\", "furniture")):
        if key in model:
            return name
    return {"FURN": "furniture", "CONT": "container", "LIGH": "light", "TREE": "tree"}.get(base["type"], "other")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("out")
    ap.add_argument("--name", required=True)
    ap.add_argument("--center", type=float, nargs=2, required=True)
    ap.add_argument("--radius", type=float, default=7000)
    ap.add_argument("--blank", action="store_true",
                    help="keep only the doors, on flat ground: for a place laid out from scratch")
    a = ap.parse_args()
    cx, cy = a.center
    mid = math.floor(cx / CELL), math.floor(cy / CELL)
    esm = Esm(a.esm)
    known = bases(esm)

    near = lambda x, y: math.hypot(x - cx, y - cy)
    grid = {}           # (cell x, cell y) -> cell form
    cells = {}          # cell form -> (cell x, cell y)
    land, navs, placed, disabled = {}, [], [], {}
    for sig, form, flags, at, size, cell in world(esm):
        if sig == b"CELL":
            d = dict(fields(esm.data(flags, at, size)))
            if b"XCLC" in d and not flags & 0x400:
                cells[form] = struct.unpack_from("<ii", d[b"XCLC"])
                grid[cells[form]] = form
        elif sig == b"LAND" and cell in cells:
            x, y = cells[cell]
            if abs(x - mid[0]) <= NEAR_CELLS and abs(y - mid[1]) <= NEAR_CELLS:
                land[x, y] = heights(dict(fields(esm.data(flags, at, size)))[b"VHGT"])
        elif sig == b"NAVM" and cell in cells:
            x, y = cells[cell]
            if near((x + .5) * CELL, (y + .5) * CELL) < a.radius + CELL:
                navs.append(dict(fields(esm.data(flags, at, size))).get(b"NVNM"))
        elif sig == b"REFR":
            d = dict(fields(esm.data(flags, at, size)))
            disabled[form] = bool(flags & DISABLED)
            pos = struct.unpack_from("<3f", d[b"DATA"])
            if near(pos[0], pos[1]) < a.radius + MARGIN:
                placed.append((form, flags, d, pos, struct.unpack_from("<3f", d[b"DATA"], 12)))

    refs, used, doors = [], {}, []
    for form, flags, d, pos, rot in placed:
        base_form = struct.unpack("<I", d[b"NAME"])[0]
        base = known.get(base_form)
        if not base or not base["model"] or flags & DELETED:
            continue
        off = flags & DISABLED
        if b"XESP" in d:
            parent, how = struct.unpack_from("<II", d[b"XESP"])
            off = disabled.get(parent, False) != bool(how & 1)
        # Invisible trigger boxes drive quests, and editor markers mean nothing without their scripts.
        if off or category(base) == "marker" or (base["type"] == "ACTI" and b"XPRM" in d):
            continue
        key = "%08X" % base_form
        used[key] = dict(base, category=category(base))
        scale = struct.unpack("<f", d[b"XSCL"])[0] if b"XSCL" in d else 1.0
        ref = {"id": "o:%08X" % form, "base": key, "pos": [round(v, 1) for v in pos],
               "rot": [round(v, 4) for v in rot], "scale": round(scale, 3), "source": "original"}
        refs.append(ref)
        if b"XTEL" in d:
            doors.append({"id": ref["id"], "pos": ref["pos"], "rot": ref["rot"],
                          "leadsTo": "%08X" % struct.unpack_from("<I", d[b"XTEL"])[0]})

    # Land, one 128-unit grid over the near cells.
    side = 2 * NEAR_CELLS + 1
    cols = side * 32 + 1
    h = np.zeros((cols, cols))
    for j in range(side):
        for i in range(side):
            cell = land.get((mid[0] - NEAR_CELLS + i, mid[1] - NEAR_CELLS + j))
            if cell:
                h[j * 32:j * 32 + 33, i * 32:i * 32 + 33] = cell
    origin = [(mid[0] - NEAR_CELLS) * CELL, (mid[1] - NEAR_CELLS) * CELL]

    nav = []
    for data in navs:
        if not data:
            continue
        n = struct.unpack_from("<I", data, 16)[0]
        verts = [[round(v) for v in struct.unpack_from("<3f", data, 20 + 12 * i)] for i in range(n)]
        p = 20 + 12 * n
        m, width = struct.unpack_from("<I", data, p)[0], struct.calcsize("<3H3hfBHH")
        tris = [list(struct.unpack_from("<3H", data, p + 4 + width * i)) for i in range(m)]
        nav.append({"verts": verts, "tris": tris})

    # Arrive on the flattest walkable spot near the edge of the circle, facing the middle.
    def rough(v):
        i, j = int((v[0] - origin[0]) // STEP), int((v[1] - origin[1]) // STEP)
        return float(np.ptp(h[j - 2:j + 3, i - 2:i + 3]))

    ring = [v for part in nav for v in part["verts"] if .75 * a.radius < near(v[0], v[1]) < .85 * a.radius]
    spot = min(ring, key=rough)

    slug = "".join(c for c in a.name if c.isalnum())
    site = {"id": slug, "name": a.name, "worldspace": "IronManSite%sWorld" % slug, "offset": [0, 0, 0],
            "center": [cx, cy], "radius": a.radius,
            "boundary": [[round(cx + a.radius * math.sin(t)), round(cy + a.radius * math.cos(t))]
                         for t in np.linspace(0, 2 * math.pi, 32, endpoint=False)],
            "arrival": {"pos": spot, "heading": round(math.atan2(cx - spot[0], cy - spot[1]), 4)},
            "water": None, "doors": doors}
    if a.blank:
        # The bases stay, as the stock of things generate.py and a layout can draw on.
        refs = [r for r in refs if any(d["id"] == r["id"] for d in doors)]
        h[:] = doors[0]["pos"][2] if doors else float(np.median(h))
        site["blank"], nav = True, []
    os.makedirs(a.out, exist_ok=True)
    dump = lambda name, value: json.dump(value, open(os.path.join(a.out, name), "w"), separators=(",", ":"))
    dump("site.json", site)
    dump("objects.json", {"bases": used, "refs": refs})
    dump("navmesh.json", {"original": nav})
    dump("terrain.json", {"near": {"origin": origin, "step": STEP, "cols": cols, "rows": cols}})
    np.round(h).astype("<i2").tofile(os.path.join(a.out, "terrain_near.bin"))
    print(len(refs), "refs,", len(used), "bases,", len(doors), "doors, arrival", spot)


if __name__ == "__main__":
    main()
