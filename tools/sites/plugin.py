"""Turn a site folder into a plugin and its distant terrain, laid out like a mod's Data folder.

    python -I plugin.py <Fallout4.esm> <site folder> <out folder> --template <any terrain .BTR of the game>

Reads plan.json from the site folder if there is one: `refs` (same shape as in objects.json) are added
and the ids in `remove` are left out. The template only gives the shape of a terrain LOD file.
"""
import argparse
import json
import math
import os
import shutil
import struct
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
# First in line: an installed package is also called build.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gear-test-cell"))
import numpy as np  # noqa: E402

import lod  # noqa: E402
import navmesh_site  # noqa: E402
from build import field, group, record, zstring  # noqa: E402
from esm import CELL, COMPRESSED, MASTERS, STEP, Esm, fields, text, world  # noqa: E402

PERSISTENT, FULL_LOD = 0x400, 0x10000
CLIMATE, WATER, COC_MARKER = 0x00015F, 0x000018, 0x000032
# What is taken over from the original reference. Everything else ties it to scripts, quests or
# other references.
KEPT = (b"XMSP", b"XLIG", b"XRDS", b"XEMI", b"XALP", b"XRGB", b"XLOC")
LAND_KEPT = (b"BTXT", b"ATXT", b"VTXT", b"VCLR")
MOST_GRASSES = 10      # grass types in one quarter of a cell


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


def normals(ground, x, y, step=STEP):
    nx = ground(x - step, y) - ground(x + step, y)
    ny = ground(x, y - step) - ground(x, y + step)
    n = np.stack([nx, ny, np.full(nx.shape, 2.0 * step)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def land_record(ground, cx, cy, original, fallback, paint=None):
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
    flags = struct.unpack("<I", original[0][1])[0] if original and original[0][0] == b"DATA" else 0x19
    if paint:
        flags |= 0x04       # "has texture layers": without it the game ignores the paint
    body = field(b"DATA", struct.pack("<I", flags))
    body += field(b"VNML", vnml) + field(b"VHGT", vhgt)
    if paint:
        return body + paint.cell(cx, cy)
    if original:
        return body + join((k, v) for k, v in original if k in LAND_KEPT)
    for quadrant in range(4):
        body += field(b"BTXT", struct.pack("<IBBh", fallback, quadrant, 0, -1))
    return body


class Paint:
    """paint.json names ground textures (LTEX); paint_near.bin says how strongly each covers the base,
    one byte per layer and point of the near terrain grid. paint.json may also bring textures of its own:
    "textures": {name: {"like": LTEX, "grass": [{"like": GRAS, "model": path, "factor": size, "density": multiple (optional)}],
    "files": {"d": path, "n": path, "s": path} (optional, else the textures of "like")}}. Their
    records are built here, in self.records, with form ids from `new`."""

    def __init__(self, esm, folder, origin, shape, new):
        info = json.load(open(os.path.join(folder, "paint.json")))
        found = {}                      # EditorID -> (form, fields) of the game's textures and grasses
        sets = {}                       # form -> fields of the game's texture sets
        made = {}                       # our texture sets by their files
        for sig, a0, z in esm.top_groups():
            if sig in (b"LTEX", b"GRAS", b"TXST"):
                for _, form, flags, at, size, _ in esm.records(a0, z):
                    parts = list(fields(esm.data(flags, at, size)))
                    if sig == b"TXST":
                        sets[form] = dict(parts)
                    else:
                        found[text(dict(parts).get(b"EDID", b""))] = form, parts
        forms = {name: form for name, (form, _) in found.items()}
        counts = {}                     # our ground texture -> how many grasses it grows
        grasses, textures, painted = b"", b"", b""
        for name, spec in info.get("textures", {}).items():
            grown = []
            for grass in spec["grass"]:
                form, factor = new(), grass["factor"]
                parts = dict(found[grass["like"]][1])
                bounds = [round(v * factor) for v in struct.unpack("<6h", parts[b"OBND"])]
                data = bytearray(parts[b"DATA"])
                data[0] = min(255, round(data[0] * grass.get("density", 1)))        # the first byte is the density
                grasses += record(b"GRAS", form, field(b"EDID", zstring("%s_%s_%d" % (name, grass["like"], round(factor * 100))))
                                  + field(b"OBND", struct.pack("<6h", *bounds))
                                  + field(b"MODL", zstring(grass["model"])) + field(b"DATA", bytes(data)))
                grown.append(form)
            forms[name] = new()
            counts[forms[name]] = len(grown)
            kept = [(k, v) for k, v in found[spec["like"]][1] if k not in (b"EDID", b"GNAM")]
            if "files" in spec:
                # One set for all that use the same files: with a set each, ground where they met went black.
                key = tuple(sorted(spec["files"].items()))
                if key not in made:
                    like = sets[struct.unpack("<I", dict(kept)[b"TNAM"])[0]]
                    made[key] = new()
                    painted += record(b"TXST", made[key], field(b"EDID", zstring(name + "Set"))
                                      + field(b"OBND", like[b"OBND"])
                                      + b"".join(field(tag, zstring(spec["files"][k])) for tag, k in
                                                 ((b"TX00", "d"), (b"TX01", "n"), (b"TX07", "s")))
                                      + field(b"DNAM", like[b"DNAM"]))
                kept = [(k, struct.pack("<I", made[key]) if k == b"TNAM" else v) for k, v in kept]
            textures += record(b"LTEX", forms[name], field(b"EDID", zstring(name)) + join(kept)
                               + b"".join(field(b"GNAM", struct.pack("<I", g)) for g in grown))
        self.records = (group(b"LTEX", 0, textures) + group(b"GRAS", 0, grasses)) if textures else b""
        if painted:
            self.records = group(b"TXST", 0, painted) + self.records
        self.base = forms[info["base"]]
        self.grasses = counts
        self.layers = [forms[name] for name in info["layers"]]
        self.alpha = np.fromfile(os.path.join(folder, "paint_near.bin"), "u1").reshape(len(self.layers), *shape)
        self.origin = origin

    def cell(self, cx, cy):
        """The texture fields of one cell's LAND, quadrant by quadrant: SW, SE, NW, NE."""
        row, col = (cy * CELL - self.origin[1]) // STEP, (cx * CELL - self.origin[0]) // STEP
        body = b""
        for quadrant in range(4):
            r, c = row + 16 * (quadrant // 2), col + 16 * (quadrant % 2)
            body += field(b"BTXT", struct.pack("<IBBh", self.base, quadrant, 0, -1))
            number = 0
            here = [(form, layer[r:r + 17, c:c + 17].ravel()) for form, layer in zip(self.layers, self.alpha)]
            here = [(form, patch) for form, patch in here if patch.any()]
            # A quarter grows at most MOST_GRASSES kinds of grass: where zones blend, the thinnest layers go.
            while self.grasses.get(self.base, 0) + sum(self.grasses.get(f, 0) for f, _ in here) > MOST_GRASSES:
                thinnest = min((i for i, (f, _) in enumerate(here) if self.grasses.get(f, 0)),
                               key=lambda i: int(here[i][1].sum()), default=None)
                if thinnest is None:
                    break
                del here[thinnest]
            for form, patch in here:
                points = np.flatnonzero(patch)
                body += field(b"ATXT", struct.pack("<IBBH", form, quadrant, 0, number))
                body += field(b"VTXT", b"".join(struct.pack("<HHf", i, 0, patch[i] / 255) for i in points))
                number += 1
        return body


def picture(folder, step):
    """distant.bin: the color of the distant ground, RGB bytes every `step` units over the far terrain, south
    row first. Returns (x, y) -> RGB."""
    far = json.load(open(os.path.join(folder, "terrain.json")))["far"]
    side = (far["cols"] - 1) * far["step"] // step + 1
    rgb = np.fromfile(os.path.join(folder, "distant.bin"), "u1").reshape(side, side, 3).astype(float)

    def at(x, y):
        gx = np.clip((x - far["origin"][0]) / step, 0, side - 1.001)
        gy = np.clip((y - far["origin"][1]) / step, 0, side - 1.001)
        i, j = gx.astype(int), gy.astype(int)
        fx, fy = (gx - i)[..., None], (gy - j)[..., None]
        return ((rgb[j, i] * (1 - fx) + rgb[j, i + 1] * fx) * (1 - fy)
                + (rgb[j + 1, i] * (1 - fx) + rgb[j + 1, i + 1] * fx) * fy)

    return at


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
    known = dict(objects["bases"], **plan.get("bases", {}))      # hand-placed things bring their own
    ground = Ground(a.site)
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
    # "o:<form>", and copies of one add a suffix.
    wanted_refs = {int(r["id"][2:10], 16) for r in refs if r["id"].startswith("o:")}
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
    # DLC pieces make their DLC a master. New records come after the last master.
    used = sorted({int(r["base"], 16) >> 24 for r in refs if not known[r["base"]].get("new")} - {0})
    masters = [MASTERS[0]] + [MASTERS[i] for i in used]
    renumber = lambda base: masters.index(MASTERS[base >> 24]) << 24 | base & 0xFFFFFF
    new = lambda: len(masters) << 24 | next(ids)
    paint = None
    if os.path.exists(os.path.join(a.site, "paint.json")):
        paint = Paint(esm, a.site, origin, near_h.shape, new)
    form_of = {r["id"]: new() for r in refs}
    # Statics the site brings along (bent road pieces), with meshes under its files folder.
    statics, static_of = b"", {}
    for key, base in known.items():
        if base.get("new"):
            static_of[key] = new()
            statics += record(b"STAT", static_of[key], field(b"EDID", zstring(base["edid"]))
                              + field(b"OBND", struct.pack("<6h", *base["bounds"])) + field(b"MODL", zstring(base["model"])))
    # Material swaps the site brings along: {name: [[material, replacement]]}, used by refs with "swap".
    swaps, swap_of = b"", {}
    for swap, pairs in objects.get("swaps", {}).items():
        swap_of[swap] = new()
        swaps += record(b"MSWP", swap_of[swap], field(b"EDID", zstring(swap)) + b"".join(
            field(b"BNAM", zstring(old)) + field(b"SNAM", zstring(replacement)) for old, replacement in pairs))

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
            was = struct.unpack("<6f", originals[int(r["id"][2:10], 16)][b"DATA"])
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
        source = originals.get(int(r["id"][2:10], 16)) if r["id"].startswith("o:") else None
        parts = [(b"NAME", struct.pack("<I", static_of.get(r["base"]) or renumber(int(r["base"], 16))))]
        flags = 0
        if r["id"] in door_data:
            parts.append((b"XTEL", struct.pack("<I", door_data[r["id"]]) + source[b"XTEL"][4:]))
            flags = PERSISTENT
        if source:
            # The shelter's door opens with a quest's key; without the lock it just opens.
            parts += [(k, source[k]) for k in KEPT if k in source and not (k == b"XLOC" and r["id"] in door_data)]
        if r.get("swap"):
            parts.append((b"XMSP", struct.pack("<I", swap_of[r["swap"]])))
        if abs(r["scale"] - 1) > .001:
            parts.append((b"XSCL", struct.pack("<f", r["scale"])))
        parts.append((b"DATA", struct.pack("<6f", *r["pos"], *r["rot"])))
        # Big things past the circle are drawn however far off the player is.
        # So are pieces a site marks "far" (ruins seen across open ground).
        if (away > radius + 2500 or r.get("far")) and size > 450:
            flags = PERSISTENT | FULL_LOD
        elif key not in wanted_cells:
            small_far += 1
            continue
        out = record(b"ACHR" if base.get("type") == "NPC_" else b"REFR", form_of[r["id"]], join(parts), flags)
        (persistent if flags & PERSISTENT else in_cell.setdefault(key, [])).append(out)

    arrival = site["arrival"]
    ax, ay = arrival["pos"][:2]
    start = math.floor(ax / CELL), math.floor(ay / CELL)
    in_cell.setdefault(start, []).append(record(b"REFR", new(), join([
        (b"NAME", struct.pack("<I", COC_MARKER)),
        (b"DATA", struct.pack("<6f", ax, ay, float(ground(ax, ay)) + 10, 0, 0, arrival["heading"]))]), PERSISTENT))
    persistent.append(in_cell[start].pop())

    world_form = new()
    reach = plan.get("navmesh_cells", 3)       # cells to each side of the middle
    walk = [c for c in near_cells if max(abs(c[0] - math.floor(cx / CELL)), abs(c[1] - math.floor(cy / CELL))) <= reach]
    meshes = navmesh_site.build(walk, ground, refs, known, new)
    blocks = {}
    for cell_x, cell_y in near_cells:
        form = new()
        body = field(b"EDID", zstring(name)) if (cell_x, cell_y) == start else b""
        body += field(b"DATA", struct.pack("<H", 0)) + field(b"XCLC", struct.pack("<iiI", cell_x, cell_y, 0))
        body += field(b"LTMP", bytes(4)) + field(b"XCLW", bytes.fromhex("ffff7f7f"))
        # The game's own ground textures wherever it has them, so the paint has no edge. A blank site
        # starts from plain dirt inside its circle, or the old paths would show through the new layout.
        plain = site.get("blank") and math.hypot((cell_x + .5) * CELL - cx, (cell_y + .5) * CELL - cy) < radius
        contents = record(b"LAND", new(), land_record(ground, cell_x, cell_y,
                                                      None if plain else lands.get((cell_x, cell_y)), dirt, paint))
        contents += b"".join(in_cell.get((cell_x, cell_y), []))
        if (cell_x, cell_y) in meshes:
            mesh_form, mesh = meshes[cell_x, cell_y]
            contents += record(b"NAVM", mesh_form,
                               field(b"NVNM", navmesh_site.nvnm(mesh, world_form, (cell_x, cell_y))) + field(b"MNAM", b""))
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
        was, now = moved[door]

        def relink(v):              # where the player comes out keeps its place in front of the door
            x, y, z = struct.unpack_from("<3f", v, 4)
            rx, ry, heading = struct.unpack_from("<3f", v, 16)
            turn = now[5] - was[5]          # clockwise, like headings
            dx, dy = x - was[0], y - was[1]
            pos = (now[0] + dx * math.cos(turn) + dy * math.sin(turn),
                   now[1] - dx * math.sin(turn) + dy * math.cos(turn), now[2] + z - was[2])
            return struct.pack("<I6f", target, *pos, rx, ry, heading + turn) + v[28:]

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
    body = (paint.records if paint else b"") + (group(b"STAT", 0, statics) if statics else b"") + (group(b"MSWP", 0, swaps) if swaps else b"") + (group(b"CELL", 0, top) if top else b"") + worlds
    if meshes:
        lines = b"".join(field(b"NVMI", navmesh_site.index_line(f, m, world_form, c)) for c, (f, m) in meshes.items())
        body += group(b"NAVI", 0, record(b"NAVI", navmesh_site.NAVI, field(b"NVER", struct.pack("<I", 15)) + lines))

    data = field(b"HEDR", struct.pack("<fII", 1.0, count(body), next(ids))) + field(b"CNAM", zstring("AlexDickerson"))
    data += field(b"SNAM", zstring("Dev only. Rebuild with tools/sites."))
    data += b"".join(field(b"MAST", zstring(m)) + field(b"DATA", bytes(8)) for m in masters)
    os.makedirs(a.out, exist_ok=True)
    plugin = os.path.join(a.out, name + ".esp")
    with open(plugin, "wb") as f:
        f.write(record(b"TES4", 0, data) + body)
    if os.path.isdir(os.path.join(a.site, "files")):        # loose files the site brings along
        shutil.copytree(os.path.join(a.site, "files"), a.out, dirs_exist_ok=True)
    color = site.get("distant_color", lod.GROUND)
    if "distant_step" in site:
        color = picture(a.site, site["distant_step"])
    lod.write(a.out, site["worldspace"], sw, ground, normals, a.template, color)
    print(plugin, os.path.getsize(plugin), "bytes;", len(persistent), "persistent refs,",
          sum(map(len, in_cell.values())), "in cells,", small_far, "small far ones left out,",
          len(interiors), "interior doors relinked")


if __name__ == "__main__":
    main()
