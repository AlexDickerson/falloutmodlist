"""Turn a site folder into a plugin and its distant terrain, laid out like a mod's Data folder.

    python -I plugin.py <Fallout4.esm> <site folder> <out folder> --template <any terrain .BTR of the game>

Reads plan.json from the site folder if there is one: `terrain` edits reshape the ground and what stands
on it moves along, `refs` (same shape as in objects.json) are added where they say, and the ids in
`remove` are left out. The template only gives the shape of a terrain LOD file.
"""
import argparse
import json
import math
import os
import struct
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gear-test-cell"))
import numpy as np  # noqa: E402

import lod  # noqa: E402
from build import field, group, record, zstring  # noqa: E402
from esm import CELL, COMPRESSED, STEP, Esm, fields, world  # noqa: E402

PERSISTENT, FULL_LOD = 0x400, 0x10000
CLIMATE, WATER, COC_MARKER = 0x00015F, 0x000018, 0x000032
OWN = 1 << 24
# What is taken over from the original reference. Everything else ties it to scripts, quests or
# other references.
KEPT = (b"XMSP", b"XLIG", b"XRDS", b"XEMI", b"XALP", b"XRGB", b"XLOC")
LAND_KEPT = (b"BTXT", b"ATXT", b"VTXT", b"VCLR")


def count(data):
    """Records and groups, as HEDR counts them."""
    at, n = 0, 0
    while at < len(data):
        sig, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        n += 1
        at += 24 if sig == b"GRUP" else 24 + size
    return n


def join(parts):
    return b"".join(field(k, v) for k, v in parts)


class Ground:
    def __init__(self, folder):
        info = json.load(open(os.path.join(folder, "terrain.json")))
        self.layers = []
        for name in ("far", "near"):
            g = info[name]
            h = np.fromfile(os.path.join(folder, "terrain_%s.bin" % name), "<i2").reshape(g["rows"], g["cols"])
            self.layers.append((g["origin"], g["step"], h.astype(float)))
        self.near = self.layers[1]

    def __call__(self, x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        out = None
        for origin, step, h in self.layers:
            gx, gy = (x - origin[0]) / step, (y - origin[1]) / step
            rows, cols = h.shape
            i = np.clip(np.floor(gx).astype(int), 0, cols - 2)
            j = np.clip(np.floor(gy).astype(int), 0, rows - 2)
            fx, fy = np.clip(gx - i, 0, 1), np.clip(gy - j, 0, 1)
            v = (h[j, i] * (1 - fx) * (1 - fy) + h[j, i + 1] * fx * (1 - fy)
                 + h[j + 1, i] * (1 - fx) * fy + h[j + 1, i + 1] * fx * fy)
            inside = (gx >= 0) & (gy >= 0) & (gx <= cols - 1) & (gy <= rows - 1)
            out = v if out is None else np.where(inside, v, out)
        return out


def reshape(ground, edits):
    """Apply plan.json's terrain edits, in order, to both height grids."""
    for origin, step, h in ground.layers:
        xs, ys = np.meshgrid(origin[0] + step * np.arange(h.shape[1]), origin[1] + step * np.arange(h.shape[0]))
        for edit in edits:
            inside = np.zeros(h.shape, bool)
            away = np.full(h.shape, np.inf)
            pts = edit["pts"]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if y0 != y1:
                    inside ^= ((ys < y0) != (ys < y1)) & (xs < x0 + (ys - y0) * (x1 - x0) / (y1 - y0))
                dx, dy = x1 - x0, y1 - y0
                t = np.clip(((xs - x0) * dx + (ys - y0) * dy) / max(dx * dx + dy * dy, 1), 0, 1)
                away = np.minimum(away, np.hypot(xs - x0 - t * dx, ys - y0 - t * dy))
            weight = np.where(inside, 1.0, np.clip(1 - away / max(edit.get("slope", 0), 1), 0, 1))
            change = edit["height"] - h if edit["mode"] == "flat" else edit["height"]
            h += weight * change


def normals(ground, x, y, step=STEP):
    nx = ground(x - step, y) - ground(x + step, y)
    ny = ground(x, y - step) - ground(x, y + step)
    n = np.stack([nx, ny, np.full(nx.shape, 2.0 * step)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def land_record(ground, cx, cy, original, fallback):
    xs, ys = np.meshgrid(cx * CELL + STEP * np.arange(33), cy * CELL + STEP * np.arange(33))
    h = np.round(ground(xs, ys) / 8).astype(int)
    grads = bytearray()
    for r in range(33):
        before = h[r - 1, 0] if r else h[0, 0]
        row = np.diff(h[r], prepend=before)
        if np.abs(row).max() > 127:
            raise SystemExit("ground too steep in cell %d,%d" % (cx, cy))
        grads += row.astype(np.int8).tobytes()
    vhgt = struct.pack("<f", float(h[0, 0])) + bytes(grads) + bytes(3)
    vnml = np.round(normals(ground, xs, ys) * 127).astype(np.int8).tobytes()
    body = field(b"DATA", original[0][1] if original and original[0][0] == b"DATA" else struct.pack("<I", 0x19))
    body += field(b"VNML", vnml) + field(b"VHGT", vhgt)
    if original:
        return body + join((k, v) for k, v in original if k in LAND_KEPT)
    for quadrant in range(4):
        body += field(b"BTXT", struct.pack("<IBBh", fallback, quadrant, 0, -1))
    return body


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("esm")
    ap.add_argument("site")
    ap.add_argument("out")
    ap.add_argument("--template", required=True)
    a = ap.parse_args()
    load = lambda name: json.load(open(os.path.join(a.site, name)))
    site, objects = load("site.json"), load("objects.json")
    refs = objects["refs"]
    plan = load("plan.json") if os.path.exists(os.path.join(a.site, "plan.json")) else {}
    known = objects["bases"]
    ground = Ground(a.site)
    lifted = {}
    if plan.get("terrain"):
        before = Ground(a.site)
        reshape(ground, plan["terrain"])
        for r in refs:
            x, y, z = r["pos"]
            lifted[r["id"]] = float(ground(x, y) - before(x, y))
            r["pos"] = [x, y, z + lifted[r["id"]]]
    gone = set(plan.get("remove", []))
    refs = [r for r in refs if r["id"] not in gone] + plan.get("refs", [])
    esm = Esm(a.esm)
    cx, cy = site["center"]
    radius = site["radius"]
    name = "IronManSite_" + site["id"]
    origin, step, near_h = ground.near
    side = (near_h.shape[0] - 1) // 32
    low = origin[0] // CELL, origin[1] // CELL
    near_cells = [(low[0] + i, low[1] + j) for j in range(side) for i in range(side)]

    # From the game: the land and reference records we take over, and the interiors behind the doors.
    wanted_refs = {int(r["id"][2:], 16) for r in refs if r["id"].startswith("o:")}
    wanted_cells = set(near_cells)
    cells, lands, originals = {}, {}, {}
    for sig, form, flags, at, size, cell in world(esm):
        if sig == b"CELL" and not flags & PERSISTENT:
            d = dict(fields(esm.data(flags, at, size)))
            if b"XCLC" in d:
                xy = struct.unpack_from("<ii", d[b"XCLC"])
                if xy in wanted_cells:
                    cells[form] = xy
        elif sig == b"LAND" and cell in cells:
            lands[cells[cell]] = list(fields(esm.data(flags, at, size)))
        elif sig == b"REFR" and form in wanted_refs:
            originals[form] = dict(fields(esm.data(flags, at, size)))
    textures = {}
    for parts in lands.values():
        for k, v in parts:
            if k == b"BTXT":
                textures[v[:4]] = textures.get(v[:4], 0) + 1
    dirt = struct.unpack("<I", max(textures, key=textures.get))[0]

    ids = iter(range(0x800, 0xFFFFFF))
    new = lambda: OWN | next(ids)
    form_of = {r["id"]: new() for r in refs}

    doors_in = {int(d["leadsTo"], 16): d["id"] for d in site["doors"] if d["id"] in form_of}
    interiors, door_data = [], {}
    for sig, a0, z in esm.top_groups():
        if sig != b"CELL":
            continue
        last = None
        for s, form, flags, at, size, cell in esm.records(a0, z):
            if s == b"CELL":
                last = form, flags, at, size
            elif form in doors_in:
                parts = list(fields(esm.data(flags, at, size)))
                door_data[doors_in[form]] = form
                interiors.append((last, form, flags & ~COMPRESSED, parts))

    # Where each door stood in the game, to move the spot in front of it along with it.
    moved = {}
    for r in refs:
        if r["id"] in door_data:
            was = struct.unpack("<6f", originals[int(r["id"][2:], 16)][b"DATA"])
            moved[door_data[r["id"]]] = was, (*r["pos"], *r["rot"])

    in_cell, persistent = {}, []
    small_far = 0
    for r in refs:
        base = known[r["base"]]
        x, y, _ = r["pos"]
        key = math.floor(x / CELL), math.floor(y / CELL)
        b = base["bounds"]
        size = max(b[3] - b[0], b[4] - b[1], b[5] - b[2]) * r["scale"]
        away = math.hypot(x - cx, y - cy)
        source = originals.get(int(r["id"][2:], 16)) if r["id"].startswith("o:") else None
        parts = [(b"NAME", struct.pack("<I", int(r["base"], 16)))]
        flags = 0
        if r["id"] in door_data:
            # The arrival spot on the interior's side stays; only the door to go back to is ours.
            parts.append((b"XTEL", struct.pack("<I", door_data[r["id"]]) + source[b"XTEL"][4:]))
            flags = PERSISTENT
        if source:
            parts += [(k, source[k]) for k in KEPT if k in source]
        if abs(r["scale"] - 1) > .001:
            parts.append((b"XSCL", struct.pack("<f", r["scale"])))
        parts.append((b"DATA", struct.pack("<6f", *r["pos"], *r["rot"])))
        # Big things past the circle are drawn however far off the player is.
        if away > radius + 2500 and size > 450:
            flags = PERSISTENT | FULL_LOD
        elif key not in wanted_cells:
            small_far += 1
            continue
        out = record(b"REFR", form_of[r["id"]], join(parts), flags)
        (persistent if flags & PERSISTENT else in_cell.setdefault(key, [])).append(out)

    arrival = site["arrival"]
    ax, ay = arrival["pos"][:2]
    start = math.floor(ax / CELL), math.floor(ay / CELL)
    in_cell.setdefault(start, []).append(record(b"REFR", new(), join([
        (b"NAME", struct.pack("<I", COC_MARKER)),
        (b"DATA", struct.pack("<6f", ax, ay, float(ground(ax, ay)) + 10, 0, 0, arrival["heading"]))]), PERSISTENT))
    persistent.append(in_cell[start].pop())

    world_form = new()
    blocks = {}
    for cell_x, cell_y in near_cells:
        form = new()
        body = field(b"EDID", zstring(name)) if (cell_x, cell_y) == start else b""
        body += field(b"DATA", struct.pack("<H", 0)) + field(b"XCLC", struct.pack("<iiI", cell_x, cell_y, 0))
        body += field(b"LTMP", bytes(4)) + field(b"XCLW", bytes.fromhex("ffff7f7f"))
        inside = math.hypot((cell_x + .5) * CELL - cx, (cell_y + .5) * CELL - cy) < radius + 5000
        contents = record(b"LAND", new(), land_record(ground, cell_x, cell_y,
                                                      lands.get((cell_x, cell_y)) if inside and not site.get("blank") else None, dirt))
        contents += b"".join(in_cell.get((cell_x, cell_y), []))
        label = struct.pack("<I", form)
        block = blocks.setdefault((cell_y // 32, cell_x // 32), {})
        block.setdefault((cell_y // 8, cell_x // 8), []).append(
            record(b"CELL", form, body) + group(label, 6, group(label, 9, contents)))

    holder = new()
    label = struct.pack("<I", holder)
    children = record(b"CELL", holder, field(b"DATA", struct.pack("<H", 0))
                      + field(b"XCLC", struct.pack("<iiI", 0, 0, 0)), PERSISTENT)
    children += group(label, 6, group(label, 8, b"".join(persistent)))
    for block, subs in sorted(blocks.items()):
        body = b"".join(group(struct.pack("<hh", *sub), 5, b"".join(v)) for sub, v in sorted(subs.items()))
        children += group(struct.pack("<hh", *block), 4, body)

    half = lod.SPAN * CELL // 2
    sw = tuple((math.floor(v / CELL) - lod.SPAN // 2) // 16 * 16 for v in (cx, cy))
    head = (field(b"EDID", zstring(site["worldspace"])) + field(b"FULL", zstring(site["name"]))
            + field(b"CNAM", struct.pack("<I", CLIMATE)) + field(b"NAM2", struct.pack("<I", WATER))
            + field(b"NAM3", struct.pack("<I", WATER)) + field(b"NAM4", struct.pack("<f", -30000.0))
            + field(b"DNAM", struct.pack("<ff", 0.0, -30000.0)) + field(b"NAMA", struct.pack("<f", 1.0))
            + field(b"DATA", struct.pack("<B", 0x09))
            + field(b"NAM0", struct.pack("<ff", cx - half, cy - half))
            + field(b"NAM9", struct.pack("<ff", cx + half, cy + half)))
    worlds = group(b"WRLD", 0, record(b"WRLD", world_form, head)
                   + group(struct.pack("<I", world_form), 1, children))

    # Each interior's exit now leads to the door in the new world.
    rooms = {}
    for (cell_form, cell_flags, at, size), door, door_flags, parts in interiors:
        target = next(form_of[k] for k, v in door_data.items() if v == door)
        lift = next(lifted.get(k, 0.0) for k, v in door_data.items() if v == door)

        def relink(v):              # where the player comes out moves with the ground under the door
            z = struct.unpack_from("<f", v, 12)[0] + lift
            return struct.pack("<I", target) + v[4:12] + struct.pack("<f", z) + v[16:]

        parts = [(k, relink(v) if k == b"XTEL" else v) for k, v in parts]
        cell_parts = [(k, zstring(site["name"]) if k == b"FULL" else v)
                      for k, v in fields(esm.data(cell_flags, at, size))]
        label = struct.pack("<I", cell_form)
        rooms.setdefault(cell_form % 10, {}).setdefault(cell_form // 10 % 10, []).append(
            record(b"CELL", cell_form, join(cell_parts), cell_flags & ~COMPRESSED)
            + group(label, 6, group(label, 8, record(b"REFR", door, join(parts), door_flags))))
    top = b"".join(group(struct.pack("<i", b), 2, b"".join(
        group(struct.pack("<i", s), 3, b"".join(v)) for s, v in sorted(subs.items())))
        for b, subs in sorted(rooms.items()))
    body = (group(b"CELL", 0, top) if top else b"") + worlds

    data = field(b"HEDR", struct.pack("<fII", 1.0, count(body), next(ids))) + field(b"CNAM", zstring("AlexDickerson"))
    data += field(b"SNAM", zstring("Dev only. Rebuild with tools/sites."))
    data += field(b"MAST", zstring("Fallout4.esm")) + field(b"DATA", bytes(8))
    os.makedirs(a.out, exist_ok=True)
    plugin = os.path.join(a.out, name + ".esp")
    with open(plugin, "wb") as f:
        f.write(record(b"TES4", 0, data) + body)
    lod.write(a.out, site["worldspace"], sw, ground, normals, a.template)
    print(plugin, os.path.getsize(plugin), "bytes;", len(persistent), "persistent refs,",
          sum(map(len, in_cell.values())), "in cells,", small_far, "small far ones left out,",
          len(interiors), "interior doors relinked")


if __name__ == "__main__":
    main()
