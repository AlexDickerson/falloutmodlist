"""Build IronManPlayerHealth.esp: a fixed player health, as a multiple of a human enemy's.

usage: build.py <Fallout4.esm> <output folder> [multiple]
"""
import hashlib
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "outfits"))
from esp import subs

ENEMY = 100.0      # health of a human in IronManEnemyStats.esp
MULTIPLE = 5.0     # the value to tune
RACE = 40.0        # health the player gets from HumanRace, left alone because everyone shares it
PLAYER, HEALTH = 0x7, 0x2D4
# What Endurance and levels add. The last one is only in the game's code (0.5), so it is a new record.
SETTINGS = [(0x0E6EAC, "fAVDHealthStartEndMult"), (0x0E6F16, "fHealthEnduranceOffset"), (0x01000800, "fHealthEnduranceMult")]


def field(sig, data):
    return sig.encode() + struct.pack("<H", len(data)) + data


def record(sig, form, body, tail):
    return sig.encode() + struct.pack("<III", len(body), 0, form) + tail + body


def group(sig, body):
    return b"GRUP" + struct.pack("<I", 24 + len(body)) + sig.encode() + bytes(12) + body


def find(path, sig, form):
    with open(path, "rb") as f:
        head = f.read(24)
        at = 24 + struct.unpack_from("<I", head, 4)[0]
        while True:
            f.seek(at)
            head = f.read(24)
            if len(head) < 24:
                raise SystemExit(f"{sig} {form:06X} not found")
            size = struct.unpack_from("<I", head, 4)[0]
            if head[8:12] == sig.encode():
                body, pos = f.read(size - 24), 0
                while pos < len(body):
                    if body[pos:pos + 4] == b"GRUP":
                        pos += 24
                        continue
                    n, flags, found = struct.unpack_from("<III", body, pos + 4)
                    if found == form:
                        data = body[pos + 24:pos + 24 + n]
                        return zlib.decompress(data[4:]) if flags & 0x40000 else data, body[pos + 16:pos + 24]
                    pos += 24 + n
            at += size


def main():
    esm, out = sys.argv[1:3]
    multiple = float(sys.argv[3]) if len(sys.argv) > 3 else MULTIPLE
    data, tail = find(esm, "NPC_", PLAYER)
    body, changed = b"", 0
    for sig, value in subs(data):
        assert sig not in ("FULL", "SHRT")  # would hold string table numbers
        if sig == "PRPS":
            value = bytearray(value)
            for at in range(0, len(value), 8):
                if struct.unpack_from("<I", value, at)[0] == HEALTH:
                    struct.pack_into("<f", value, at + 4, ENEMY * multiple - RACE)
                    changed += 1
        body += field(sig, bytes(value))
    assert changed == 1
    settings = b"".join(record("GMST", form, field("EDID", name.encode() + b"\0") + field("DATA", bytes(4)), tail)
                        for form, name in SETTINGS)
    header = (field("HEDR", struct.pack("<fII", 1.0, len(SETTINGS) + 3, 0x801)) + field("CNAM", b"Iron Man\0")
              + field("MAST", b"Fallout4.esm\0") + field("DATA", bytes(8)))
    plugin = (b"TES4" + struct.pack("<III", len(header), 0x200, 0) + struct.pack("<IHH", 0, 131, 0) + header
              + group("GMST", settings) + group("NPC_", record("NPC_", PLAYER, body, tail)))
    path = os.path.join(out, "IronManPlayerHealth.esp")
    with open(path, "wb") as f:
        f.write(plugin)
    print(f"{path}: health {ENEMY * multiple:g}, {len(plugin)} bytes, md5 {hashlib.md5(plugin).hexdigest()}")


if __name__ == "__main__":
    main()
