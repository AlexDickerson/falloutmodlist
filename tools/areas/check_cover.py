"""Checks a plugin that cover.pas built, record by record: python check_cover.py <plugin> <cover.txt or mist-cover.txt>"""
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


TOWER, PARENT = 0x10C00, 0x1000800
plan = [line.split(maxsplit=1) for line in Path(sys.argv[2]).read_text().splitlines() if line.strip()]
groups = [name for kind, name in plan if kind == "group"]
b, wrong = Path(sys.argv[1]).read_bytes(), []
layout = [line.split() for kind, file in plan if kind == "layout" for line in (Path(sys.argv[2]).parent / file).read_text().splitlines() if line.strip()]
top, *rest = records(b, 0, len(b))
masters = [v for k, v in fields(top[3]).items() if k == "MAST"]
if masters != [b"Fallout4.esm\0"]:
    wrong.append(f"masters {masters}")
if not top[2] & 0x200:
    wrong.append("not marked as light")
models = {form: (flags, fields(d)) for s, form, flags, d, _ in rest if s == "STAT"}
others = [(s, f"{f:08X}") for s, f, *_ in rest if s not in ("REFR", "STAT")]
if others != [("WRLD", "0000003C"), ("CELL", "00018AA2")]:
    wrong.append(f"unexpected records {others}")
if len(models) != len({line[0] for line in layout if len(line) == 9}):
    wrong.append(f"{len(models)} tower models")
for form, (flags, f) in models.items():
    if flags or "MNAM" in f or not f["MODL"].upper().startswith(b"LOD\\NEIGHBORHOODS\\"):
        wrong.append(f"tower model {form:08X} flags {flags:X}, {f.get('MODL')}")
found = {form: (flags, fields(d), path) for s, form, flags, d, path in rest if s == "REFR"}
for i, name in enumerate(groups):
    flags, f, path = found.pop(PARENT + i, (0, {}, [0]))
    if flags != 0xC00 or f["NAME"] != b"\x3b\0\0\0" or path[-1] != (0x18AA2, 8):
        wrong.append(f"enable parent of {name}: flags {flags:X}")
if len(found) != len(layout):
    wrong.append(f"{len(found)} pieces, but {len(layout)} lines")


def key(name, values):
    return name, *(round(v) for v in values[:3])


wanted = {}
for line in layout:
    tower = len(line) == 9
    wanted[key("tower" if tower else int(line[0], 16), [float(v) for v in line[1:4]])] = line
for form, (flags, f, path) in found.items():
    values, name = struct.unpack("<6f", f["DATA"]), struct.unpack("<I", f["NAME"])[0]
    line = wanted.pop(key("tower" if name in models else name, values), None)
    if not line:
        wrong.append(f"{form:08X} has no line: {name:08X} {values}")
        continue
    right = all(abs(math.remainder(a - math.radians(float(w)), 2 * math.pi)) < 0.001 for a, w in zip(values[3:], line[4:7]))
    if len(line) == 9:
        right = right and flags == TOWER and abs(struct.unpack("<f", f["XSCL"])[0] - float(line[7])) < 0.001 and struct.unpack_from("<I", f["XESP"])[0] == PARENT + groups.index(line[8]) and f["XESP"][4] == 0
    elif len(line) == 8:
        right = right and flags == 0x400 and abs(struct.unpack("<f", f["XSCL"])[0] - float(line[7])) < 0.001
    else:
        right = right and flags == 0x10400
    if not right or form >> 24 != 1 or not 0x800 <= form & 0xFFFFFF <= 0xFFF or path[-1] != (0x18AA2, 8):
        wrong.append(f"{form:08X} flags {flags:X} {values}, wanted {line}")
wrong += [f"missing: {' '.join(line)}" for line in wanted.values()]
print("\n".join(wrong) or f"all {len(found)} pieces are right, {len(models)} tower models")
sys.exit(bool(wrong))
