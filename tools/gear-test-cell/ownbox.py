"""One box in the range with every item of one plugin, as its own plugin.

    python ownbox.py --plugin Some.esp --room IronManKillhouse.esp --box GearTestOutfits.esp
                     --name GearTestSome.esp --label "Outfits: some" --out ready

For a plugin listed in own-boxes.txt (see README.md). The box plugin masters only the base game
and that plugin, so the main boxes never depend on it. The items are read from the plugin, so it
has to be rebuilt when the plugin gains some.
"""
import argparse
import os
import struct

import esp
import scan
from build import HIGH, LOWEST, ROOM, field, group, header, record, zstring
from coverage import CHECKED
from suitbox import FACING, room_record, template

BOX_ID, PLACED_ID = 0x800, 0x801
SPOT = (196.0, -320.0)          # right of the Sanctuary button


def items(path):
    """[(object id, count, name)] for what coverage.py requires of this plugin."""
    p = esp.Plugin(path, os.path.basename(path))
    found = []
    for sig, form, flags, off, size in p.records(tuple(CHECKED)):
        rec = scan.parse(p, sig, form, flags, p.data(flags, off, size))
        if rec["key"][0] == p.name and rec["name"] and not flags & (4 | 0x20):
            found.append((form & 0xFFFFFF, CHECKED[sig], rec["name"]))
    return sorted(found)


def plugin(room, box, master, label, spot, found, name):
    entries = [(1 << 24 | item, count, text) for item, count, text in found]
    return container(room, box, ["Fallout4.esm", master], label, spot, entries, name)


def container(room, box, masters, label, spot, found, name):
    """Write one range box. Item IDs use indices in this file's master list."""
    own = len(masters) << 24
    data = field(b"EDID", zstring(os.path.splitext(name)[0] + "_Box")) + field(b"OBND", box["OBND"])
    data += field(b"FULL", zstring(label)) + field(b"MODL", box["MODL"]) + field(b"MODT", box["MODT"])
    data += field(b"COCT", struct.pack("<I", len(found)))
    for item, count, _ in found:
        data += field(b"CNTO", struct.pack("<Ii", item, count))
    data += field(b"DATA", struct.pack("<Bf", 2, 0.0))
    placed = record(b"REFR", own | PLACED_ID, field(b"NAME", struct.pack("<I", own | BOX_ID))
                    + field(b"DATA", struct.pack("<6f", *spot, LOWEST + HIGH, 0.0, 0.0, FACING)))
    where = struct.pack("<I", ROOM)
    cell = record(b"CELL", ROOM, b"".join(field(k.encode(), v) for k, v in room))
    cell += group(where, 6, group(where, 9, placed))
    cell = group(struct.pack("<i", ROOM % 10), 2, group(struct.pack("<i", ROOM // 10 % 10), 3, cell))
    # the box, the reference, the cell, 2 top groups and 4 around the reference
    return (header(masters, 3 + 2 + 4, PLACED_ID + 1)
            + group(b"CONT", 0, record(b"CONT", own | BOX_ID, data)) + group(b"CELL", 0, cell))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", required=True)
    ap.add_argument("--room", required=True, help="a plugin that copies the range's cell, such as IronManKillhouse.esp")
    ap.add_argument("--box", required=True, help="a plugin whose first box lends its model, such as GearTestOutfits.esp")
    ap.add_argument("--name", required=True, help="the box plugin's file name; starts with GearTest")
    ap.add_argument("--label", required=True)
    ap.add_argument("--spot", nargs=2, type=float, default=SPOT, metavar=("X", "Y"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not (a.name.lower().startswith("geartest") and a.name.lower().endswith(".esp")):
        ap.error("--name has to be GearTest....esp, or scan.py and coverage.py won't know it")
    found = items(a.plugin)
    if not found:
        raise SystemExit(f"{a.plugin} has nothing to box")
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, a.name)
    master = os.path.basename(a.plugin)
    with open(path, "wb") as f:
        f.write(plugin(room_record(a.room), template(a.box), master, a.label, a.spot, found, a.name))
    p = esp.Plugin(path, a.name)                # read it back
    start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
    assert sum(1 for _ in p.walk(start, len(p.buf))) == struct.unpack_from("<I", p.buf, 24 + 10)[0]
    assert p.light and p.masters == ["fallout4.esm", master.lower()]
    for _, count, label in found:
        print(f"{count} x {label}")
    print(f"{a.name} written: {len(found)} items")


if __name__ == "__main__":
    main()
