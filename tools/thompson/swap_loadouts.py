"""Swaps the base game's Thompson for the Day of Infamy one in a built IronManLoadouts.esp, whatever else it holds.

    python -I swap_loadouts.py <live IronManLoadouts.esp> <output IronManLoadouts.esp>

Adds M1928A1.esp as a master (before WeaponBalance.esp) and repoints every list entry. Nothing else changes.
"""
import hashlib
import struct
import sys

src, out = sys.argv[1:3]
data = open(src, "rb").read()
NEW, OLD_GUN, NEW_GUN = b"M1928A1.esp\0", 0x0015B043, 0x000F99


def subs(body):
    o = 0
    while o < len(body):
        sig, size = body[o:o + 4], struct.unpack_from("<H", body, o + 4)[0]
        assert sig != b"XXXX"
        yield sig, body[o + 6:o + 6 + size]
        o += 6 + size


def sub(sig, value):
    return sig + struct.pack("<H", len(value)) + value


size = struct.unpack_from("<I", data, 4)[0]
head = list(subs(data[24:24 + size]))
masters = [v for s, v in head if s == b"MAST"]
assert NEW not in masters and masters[0] == b"Fallout4.esm\0"
at = masters.index(b"WeaponBalance.esp\0")


def form(f):
    return f + (1 << 24) if f >> 24 >= at else f


def forms(value, offsets):
    value = bytearray(value)
    for o in offsets:
        struct.pack_into("<I", value, o, form(struct.unpack_from("<I", value, o)[0]))
    return bytes(value)


swapped = 0


def lvli(sig, value):
    global swapped
    if sig == b"LVLO":
        if struct.unpack_from("<I", value, 4)[0] == OLD_GUN:
            swapped += 1
            return value[:4] + struct.pack("<I", at << 24 | NEW_GUN) + value[8:]
        return forms(value, (4,))
    if sig == b"LLKC":
        return forms(value, range(0, len(value), 8))
    if sig in (b"LVLG", b"LVSG"):
        return forms(value, (0,))
    assert sig in (b"EDID", b"OBND", b"LVLD", b"LVLM", b"LVLF", b"LLCT", b"ONAM"), sig
    return value


def walk(o, end):
    result = b""
    while o < end:
        kind = data[o:o + 4]
        length = struct.unpack_from("<I", data, o + 4)[0]
        if kind == b"GRUP":
            inner = walk(o + 24, o + length)
            result += kind + struct.pack("<I", len(inner) + 24) + data[o + 8:o + 24] + inner
            o += length
            continue
        flags, fid = struct.unpack_from("<II", data, o + 8)
        assert kind == b"LVLI" and not flags & 0x40000, (kind, flags)
        body = b"".join(sub(s, lvli(s, v)) for s, v in subs(data[o + 24:o + 24 + length]))
        result += kind + struct.pack("<III", len(body), flags, form(fid)) + data[o + 16:o + 24] + body
        o += 24 + length
    return result


rest = walk(24 + size, len(data))
new_head = b""
for s, v in head:
    if s == b"MAST" and v == masters[at]:
        new_head += sub(b"MAST", NEW) + sub(b"DATA", bytes(8))
    new_head += sub(s, v)
assert swapped, "the input holds no base game Thompson"
result = b"TES4" + struct.pack("<I", len(new_head)) + data[8:24] + new_head + rest
open(out, "wb").write(result)
print(swapped, "entries swapped,", len(result), "bytes, md5", hashlib.md5(result).hexdigest())
