"""Checks AreasCover.esp record by record against the layout: python check_cover.py <AreasCover.esp> <layout file>"""
import math
import struct
import sys
import zlib
from pathlib import Path


def records(b, p, end, path=()):
    while p < end:
        size = struct.unpack_from("<I", b, p + 4)[0]
        if b[p:p + 4] == b"GRUP":
            yield from records(b, p + 24, p + size, (*path, struct.unpack_from("<Ii", b, p + 8)))
            p += size
        else:
            flags, form = struct.unpack_from("<II", b, p + 8)
            d = b[p + 24:p + 24 + size]
            yield b[p:p + 4].decode(), form, flags, zlib.decompress(d[4:]) if flags & 0x40000 else d, path
            p += 24 + size


def fields(d):
    p, big, r = 0, None, {}
    while p + 6 <= len(d):
        name, size = d[p:p + 4], struct.unpack_from("<H", d, p + 4)[0]
        p += 6
        if name == b"XXXX":
            big = struct.unpack_from("<I", d, p)[0]
        else:
            size, big = (size if big is None else big), None
            r.setdefault(name.decode(), d[p:p + size])
        p += size
    return r


b, wrong = Path(sys.argv[1]).read_bytes(), []
layout = [line.split() for line in Path(sys.argv[2]).read_text().splitlines() if line.strip()]
top, *rest = records(b, 0, len(b))
masters = [v for k, v in fields(top[3]).items() if k == "MAST"]
if masters != [b"Fallout4.esm\0"]:
    wrong.append(f"masters {masters}")
if not top[2] & 0x200:
    wrong.append("not marked as light")
others = [(s, f"{f:08X}") for s, f, *_ in rest if s != "REFR"]
if others != [("WRLD", "0000003C"), ("CELL", "00018AA2")]:
    wrong.append(f"unexpected records {others}")
pieces = [(form, flags, fields(d), path) for s, form, flags, d, path in rest if s == "REFR"]
if len(pieces) != len(layout):
    wrong.append(f"{len(pieces)} pieces, but {len(layout)} lines")
for (form, flags, f, path), line in zip(pieces, layout):
    values = struct.unpack("<6f", f["DATA"])
    wanted = [float(v) for v in line[1:4]] + [math.radians(float(v)) for v in line[4:]]
    near = all(abs(a - w) < 0.02 for a, w in zip(values[:3], wanted)) and all(abs(math.remainder(a - w, 2 * math.pi)) < 0.001 for a, w in zip(values[3:], wanted[3:]))
    if struct.unpack("<I", f["NAME"])[0] != int(line[0], 16) or not near or flags != 0x10400 or form >> 24 != 1 or not 0x800 <= form & 0xFFFFFF <= 0xFFF or path[-1] != (0x18AA2, 8):
        wrong.append(f"{form:08X} flags {flags:X} {values} in {path[-1]}, wanted {line}")
print("\n".join(wrong) or f"all {len(pieces)} pieces are right")
sys.exit(bool(wrong))
