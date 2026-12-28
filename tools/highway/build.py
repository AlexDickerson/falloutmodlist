"""Build IronManHighway.esp: a worldspace with a stretch of divided highway to drive on. See README.md.

    python build.py --out ready

Everything is made here: the land, its ground textures and what stands on it. Nothing from
the game is copied into the plugin, which only points at base game records.
"""
import argparse
import math
import os
import random
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gear-test-cell"))
from build import field, group, record, zstring  # noqa: E402

NAME = "IronManHighway"
CELL, STEP = 4096, 128
WEST, EAST = -4, 3                  # cells across, both included
SOUTH, NORTH = -3, 55               # cells along the road
ROAD_END = 52 * CELL                # the road runs from y 0 to here, about 3 km
QUARTER = math.pi / 2

# Fallout4.esm
CLIMATE, WATER = 0x00015F, 0x000018
ROAD = 0x020984                     # Road1Way01: 1024 long along x, 765 wide, its top just under its origin
BARRIERS = [0x001E02, 0x001E03]     # JerseyBarricade01 and 02, 128 long along x
SIGN_GANTRY = 0x0A8C79              # HighwaySignPostLG01
BILLBOARDS = [0x021D8D]                # Billboard01
TREES = [0x14825D, 0x14B7C1, 0x14B7C3]                  # TreeForestCluster01 to 03
DEAD_TREES = [0x13463C, 0x13463E, 0x134641]             # TreeBlastedForestCluster
CARS = [0x1B496D, 0x1B496E]                             # CarCoupe01 and 02, static
TRAILERS = [0x0A848F, 0x0A8494, 0x0A8495]               # TruckTrailer01 and 02
SCRUB, DIRT, FOREST = 0x19DF08, 0x19DF0C, 0x19DF06      # LTEX: they bring their own grass
# B21_Vehicles.esp
COUPE, MOTORCYCLE = 0x000800, 0x000801

LANE = 520                          # middle of each carriageway, east and west of the median
FLAT = 1500                         # the land is level this far from the median
OWN = 2 << 24


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def height(x, y):
    """Level along the road, hills at both sides and past both ends, which hide the end of the land."""
    side = smooth((abs(x) - FLAT) / 3500)
    hill = side * (1100 + 420 * math.sin(y / 3100 + x / 1900) + 260 * math.sin(y / 1300 - x / 2700))
    end = smooth((y - ROAD_END - 1500) / 5000) + smooth((-y - 1500) / 5000)
    return int(round((hill + 1200 * min(1.0, end)) / 8)) * 8


def land(cx, cy):
    ox, oy = cx * CELL, cy * CELL
    h = [[height(ox + c * STEP, oy + r * STEP) // 8 for c in range(33)] for r in range(33)]
    grads, row_start = bytearray(), h[0][0]
    for r in range(33):
        previous = row_start
        for c in range(33):
            want = h[r][c]
            step = want - previous
            assert -128 <= step <= 127, f"too steep in cell {cx},{cy}"
            grads += struct.pack("b", step)
            previous = want
        row_start = h[r][0]
    heights = struct.pack("<f", float(h[0][0])) + bytes(grads) + bytes(3)
    normals = bytearray()
    for r in range(33):
        for c in range(33):
            x, y = ox + c * STEP, oy + r * STEP
            nx = height(x - STEP, y) - height(x + STEP, y)
            ny = height(x, y - STEP) - height(x, y + STEP)
            nz = 2 * STEP
            size = math.sqrt(nx * nx + ny * ny + nz * nz)
            normals += struct.pack("3b", *(int(round(v / size * 127)) for v in (nx, ny, nz)))
    body = field(b"DATA", struct.pack("<I", 0x19)) + field(b"VNML", bytes(normals)) + field(b"VHGT", heights)
    middle = abs(ox + CELL / 2)
    texture = DIRT if middle < CELL else SCRUB if middle < 2 * CELL else FOREST
    for quadrant in range(4):
        body += field(b"BTXT", struct.pack("<IBBh", texture, quadrant, 0, -1))
    return body


def placements():
    """Everything that stands on the land, as (base, x, y, z, turn)."""
    rand = random.Random(1)         # the same road on every build
    things = []
    for i in range(ROAD_END // 1024 + 1):
        for x in (-LANE, LANE):
            things.append((ROAD, x, i * 1024, 10, QUARTER))
    for y in range(0, ROAD_END, 136):
        if rand.random() < 0.93:    # gaps where barriers are gone
            things.append((rand.choice(BARRIERS), rand.uniform(-6, 6), y, 4, QUARTER + rand.uniform(-0.05, 0.05)))
    for y in range(0, ROAD_END + 6000, 620):
        for side in (-1, 1):
            for x0, chance in ((1350, 0.55), (2300, 0.8), (3500, 0.8), (5000, 0.6)):
                if rand.random() < chance:
                    x, yy = side * (x0 + rand.uniform(-250, 450)), y + rand.uniform(-300, 300)
                    kinds = DEAD_TREES if rand.random() < 0.3 else TREES
                    things.append((rand.choice(kinds), x, yy, height(x, yy) - 30, rand.uniform(0, 6.28)))
    # Wrecks stay on the outer half of a carriageway, so there is always a way past.
    y = 6000
    while y < ROAD_END - 3000:
        side = rand.choice((-1, 1))
        kind = rand.choice(CARS + CARS + TRAILERS)
        turn = QUARTER + rand.uniform(-0.5, 0.5) + (math.pi if side < 0 else 0)
        things.append((kind, side * (LANE + rand.uniform(200, 420)), y, 12, turn))
        y += rand.uniform(2500, 6000)
    for y in range(16000, ROAD_END, 36000):
        things.append((SIGN_GANTRY, -LANE - 420, y, 0, 0.0))
    for y in range(28000, ROAD_END, 62000):
        things.append((BILLBOARDS[0], 2000, y, 500, QUARTER))
    return things


def reference(form, base, x, y, z, turn):
    body = field(b"NAME", struct.pack("<I", base)) + field(b"DATA", struct.pack("<6f", x, y, z, 0.0, 0.0, turn))
    return record(b"REFR", form, body)


def build():
    ids = iter(range(0x800, 0xFFFFFF))
    new = lambda: OWN | next(ids)
    world = new()
    in_cell = {}
    vehicles = [(OWN_VEHICLES | COUPE, LANE, 900, 20, 0.0), (OWN_VEHICLES | MOTORCYCLE, LANE + 240, 700, 20, 0.0)]
    for thing in [*placements(), *vehicles]:
        key = math.floor(thing[1] / CELL), math.floor(thing[2] / CELL)
        if WEST <= key[0] <= EAST and SOUTH <= key[1] <= NORTH:
            in_cell.setdefault(key, []).append(thing)

    def cell(cx, cy):
        form = new()
        body = b""
        if (cx, cy) == (0, 0):
            body += field(b"EDID", zstring(NAME + "Start"))        # for coc
        body += field(b"DATA", struct.pack("<H", 0)) + field(b"XCLC", struct.pack("<iiI", cx, cy, 0))
        body += field(b"LTMP", bytes(4)) + field(b"XCLW", bytes.fromhex("ffff7f7f"))
        contents = record(b"LAND", new(), land(cx, cy))
        contents += b"".join(reference(new(), *t) for t in in_cell.get((cx, cy), []))
        label = struct.pack("<I", form)
        return record(b"CELL", form, body) + group(label, 6, group(label, 9, contents))

    blocks = {}
    for cy in range(SOUTH, NORTH + 1):
        for cx in range(WEST, EAST + 1):
            block = blocks.setdefault((cy // 32, cx // 32), {})
            block.setdefault((cy // 8, cx // 8), []).append(cell(cx, cy))

    persistent = record(b"CELL", new(), field(b"DATA", struct.pack("<H", 0))
                        + field(b"XCLC", struct.pack("<iiI", 0, 0, 0)), 0x400)
    children = persistent
    for block, subs in sorted(blocks.items()):
        body = b"".join(group(struct.pack("<hh", *sub), 5, b"".join(cells)) for sub, cells in sorted(subs.items()))
        children += group(struct.pack("<hh", *block), 4, body)

    head = (field(b"EDID", zstring(NAME + "World")) + field(b"FULL", zstring("Highway"))
            + field(b"CNAM", struct.pack("<I", CLIMATE)) + field(b"NAM2", struct.pack("<I", WATER))
            + field(b"NAM3", struct.pack("<I", WATER)) + field(b"NAM4", struct.pack("<f", -8000.0))
            + field(b"DNAM", struct.pack("<ff", 0.0, -8000.0)) + field(b"NAMA", struct.pack("<f", 1.0))
            + field(b"DATA", struct.pack("<B", 0x01))
            + field(b"NAM0", struct.pack("<ff", WEST * CELL, SOUTH * CELL))
            + field(b"NAM9", struct.pack("<ff", (EAST + 1) * CELL, (NORTH + 1) * CELL)))
    top = record(b"WRLD", world, head) + group(struct.pack("<I", world), 1, children)
    body = group(b"WRLD", 0, top)
    return body, next(ids)


OWN_VEHICLES = 1 << 24              # second master


def count(data):
    """Records and groups, as HEDR counts them."""
    at, n = 0, 0
    while at < len(data):
        sig, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        n += 1
        at += 24 if sig == b"GRUP" else 24 + size
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    body, next_id = build()
    data = field(b"HEDR", struct.pack("<fII", 1.0, count(body), next_id)) + field(b"CNAM", zstring("AlexDickerson"))
    data += field(b"SNAM", zstring("Dev only. Rebuild with tools/highway."))
    for master in ("Fallout4.esm", "B21_Vehicles.esp"):
        data += field(b"MAST", zstring(master)) + field(b"DATA", bytes(8))
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, NAME + ".esp")
    with open(path, "wb") as f:     # not a light plugin: it has a worldspace with many cells
        f.write(record(b"TES4", 0, data) + body)
    print(path, os.path.getsize(path), "bytes,", count(body), "records and groups")


if __name__ == "__main__":
    main()
