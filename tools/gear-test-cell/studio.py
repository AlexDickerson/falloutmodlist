"""Build GearTestStudio.esp: an empty, evenly lit room for taking pictures. See README.md.

python studio.py --killhouse "<IronManKillhouse.esp>" --out ready

The vanilla record layouts and IDs come from the killhouse plugin, so no game files are needed.
"""
import argparse
import os
import struct

import esp
from longrange import CEILING, FLOOR, HALL_WALL, LIGHT, MARKER, OWN, PERSISTENT, field, group, open_air, record, zstring

NAME = "GearTestStudio.esp"
CELL_ID, SPOT_ID, FIRST = OWN | 0x800, OWN | 0x801, OWN | 0x802
SIZE, HEIGHT = 1024, 512
SPOT = (512.0, 256.0, 0.0)          # where coc puts you, facing the middle of the room


def placed(form, base, x, y, z=0.0, heading=0.0, extra=b"", edid=None, flags=0):
    data = field(b"EDID", zstring(edid)) if edid else b""
    data += field(b"NAME", struct.pack("<I", base)) + extra
    return record(b"REFR", form, data + field(b"DATA", struct.pack("<6f", x, y, z, 0, 0, heading * 3.14159265 / 180)), flags)


def plugin(hall):
    things = [(FLOOR, x, y, 0, 0) for x in (256, 768) for y in (256, 768)]
    for x in range(128, SIZE, 256):
        things += [(CEILING, x, y, HEIGHT - 224.0, 0) for y in range(128, SIZE, 256)]
        things += [(HALL_WALL, x, 112, 0, 270), (HALL_WALL, x, SIZE - 112, 0, 90)]
    for y in range(128, SIZE, 256):
        things += [(HALL_WALL, 112, y, 0, 0), (HALL_WALL, SIZE - 112, y, 0, 180)]
    loose = [placed(FIRST + i, *thing[:4], thing[4]) for i, thing in enumerate(things)]
    radius = field(b"XRDS", struct.pack("<f", 800.0))
    loose += [placed(FIRST + len(things) + i, LIGHT, x, y, 430.0, extra=radius)
              for i, (x, y) in enumerate((x, y) for x in (256, 768) for y in (256, 768))]
    spot = placed(SPOT_ID, MARKER, *SPOT, edid="IronManPictureSpot", flags=PERSISTENT)

    own = b"".join(field(k.encode(), v) for k, v in (
        ("EDID", zstring("IronManPictureRoom")), ("FULL", zstring("Picture room")), ("DATA", hall["DATA"]),
        ("XCLL", open_air(hall["XCLL"])), ("LTMP", hall["LTMP"]), ("XCLW", hall["XCLW"]), ("XCIM", hall["XCIM"])))
    children = group(CELL_ID, 6, group(CELL_ID, 8, spot) + group(CELL_ID, 9, b"".join(loose)))
    number = CELL_ID & 0xFFFFFF
    body = group(number % 10, 2, group(number // 10 % 10, 3, record(b"CELL", CELL_ID, own) + children))
    blob = group(b"CELL", 0, body)
    # the cell, its references, the top group, block, subblock and three groups of children
    records = len(loose) + 1 + 1 + 6
    head = field(b"HEDR", struct.pack("<fII", 1.0, records, FIRST + len(loose) - OWN))
    head += field(b"CNAM", zstring("AlexDickerson"))
    head += field(b"SNAM", zstring("Dev only: an empty room for pictures. Built by tools/gear-test-cell/studio.py."))
    head += field(b"MAST", zstring("Fallout4.esm")) + field(b"DATA", bytes(8))
    return record(b"TES4", 0, head, 0x200) + blob, len(loose) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--killhouse", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src = esp.Plugin(a.killhouse, "IronManKillhouse.esp")
    for r in src.records(("CELL",)):
        if r[0] == "CELL":
            hall = dict(esp.subs(src.data(*r[2:])))
            if hall["EDID"] == b"IronManKillhouse\0":
                break
    else:
        raise SystemExit("no killhouse cell")
    blob, refs = plugin(hall)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, NAME)
    with open(path, "wb") as f:
        f.write(blob)
    p = esp.Plugin(path, NAME)
    start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
    assert sum(1 for _ in p.walk(start, len(p.buf))) == struct.unpack_from("<I", p.buf, 24 + 10)[0]
    assert sum(r[0] == "REFR" for r in p.records(("CELL",))) == refs
    print(NAME, "written:", refs, "objects. In game: coc IronManPictureRoom")


if __name__ == "__main__":
    main()
