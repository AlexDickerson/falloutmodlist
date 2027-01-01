"""Terrain-only stand-in for a site, until a cut exists: python -I standin.py <land.bin.gz> <out site folder> <x> <y> <name> [radius in cells]

land.bin.gz (private data): records of int32 cell x, int32 cell y, 33x33 float32 heights, south row first."""
import gzip
import array
import json
import struct
import sys

src, out, x, y, name = sys.argv[1:6]
x, y = float(x), float(y)
radius = int(sys.argv[6]) if len(sys.argv) > 6 else 4
raw = gzip.open(src).read()
size = 8 + 33 * 33 * 4
cells = {}
for at in range(0, len(raw), size):
    cx, cy = struct.unpack_from("<ii", raw, at)
    cells[cx, cy] = struct.unpack_from("<1089f", raw, at + 8)
cx0, cy0 = int(x // 4096) - radius, int(y // 4096) - radius
cols = rows = (2 * radius + 1) * 32 + 1
h = [0] * (cols * rows)
for j in range(2 * radius + 1):
    for i in range(2 * radius + 1):
        c = cells.get((cx0 + i, cy0 + j))
        if not c:
            continue
        for r in range(33):
            for k in range(33):
                h[(j * 32 + r) * cols + i * 32 + k] = round(c[r * 33 + k])
px, py = (cx0 + radius - 1) * 4096, (cy0 + radius - 1) * 4096
z = h[round((y - cy0 * 4096) / 128) * cols + round((x - cx0 * 4096) / 128)]
half = 1.5 * 4096
mx, my = (cx0 + radius + .5) * 4096, (cy0 + radius + .5) * 4096
json.dump({"id": "mayoral-shelter", "name": name, "standin": True, "center": [mx, my],
           "boundary": [[mx - half, my - half], [mx + half, my - half], [mx + half, my + half], [mx - half, my + half]],
           "arrival": None, "water": None, "doors": [{"id": "door", "pos": [x, y, z], "leadsTo": name}]},
          open(out + "/site.json", "w"))
json.dump({"near": {"origin": [cx0 * 4096, cy0 * 4096], "step": 128, "cols": cols, "rows": rows}},
          open(out + "/terrain.json", "w"))
open(out + "/terrain_near.bin", "wb").write(array.array("h", h).tobytes())
json.dump({"bases": {}, "refs": []}, open(out + "/objects.json", "w"))
# check: shared edges of neighbouring cells should match if the row order is right
diff = [abs(a[r * 33 + 32] - b[r * 33]) for (i, j), a in cells.items() if (b := cells.get((i + 1, j))) for r in range(33)]
diff += [abs(a[32 * 33 + k] - b[k]) for (i, j), a in cells.items() if (b := cells.get((i, j + 1))) for k in range(33)]
print("mean edge mismatch", sum(diff) / len(diff), "height range", min(h), max(h))
