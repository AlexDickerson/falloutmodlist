"""Two boxes in the range with the editable suits and their loose parts, as their own plugin.

    python suitbox.py --room IronManKillhouse.esp --box GearTestOutfits.esp --out ready [--suits IronManSuits.esp]

GearTestSuits.esp needs IronManSuits.esp and IronManSuits2.esp, so it goes only where they go. The other GearTest
plugins don't depend on it. --suits checks that every item is in the plugin that will be loaded.
"""
import argparse
import json
import os
import struct

import esp
from build import HIGH, LOWEST, ROOM, field, group, header, record, zstring

NAME = "GearTestSuits.esp"
SUITS = "IronManSuits.esp"
SECOND = "IronManSuits2.esp"        # its suits have their own IDs, under "second" in ids.json
THIRD = "IronManSuits3.esp"         # and these under "third"
OWNERS = ("main", "second", "third")
BOX_ID, PLACED_ID = 0x800, 0x802
SPOT = (-150.0, -320.0)     # to the right of the test kit button
FACING = 3.14159            # front toward the arrival point
COPIES = 2                  # of each loose part
IDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "suits", "ids.json")


def contents():
    """[(box name, [(object id, count)])] from the IDs that tools/suits keeps."""
    with open(IDS) as f:
        ids = json.load(f)
    suits = [v for o in OWNERS for v in sorted(ids.get(f"{o} ARMO", {}).values())]
    parts = sorted(v for o in OWNERS for k, v in ids.get(f"{o} MISC", {}).items() if k.startswith("loose_"))
    return [("Suits: modular", [(i, 1) for i in suits]), ("Suits: loose parts", [(i, COPIES) for i in parts])]


def template(path):
    p = esp.Plugin(path, os.path.basename(path))
    for sig, form, flags, off, size in p.records(("CONT",)):
        return dict(esp.subs(p.data(flags, off, size)))
    raise SystemExit(f"{path} has no box to copy")


def room_record(path):
    p = esp.Plugin(path, os.path.basename(path))
    for sig, form, flags, off, size in p.records(("CELL",)):
        if sig == "CELL" and form == ROOM:
            return list(esp.subs(p.data(flags, off, size)))
    raise SystemExit(f"{path} has no copy of the range")


def plugins():
    """The suit plugins that have anything, in the order they load."""
    with open(IDS) as f:
        ids = json.load(f)
    return [name for name, owner in zip((SUITS, SECOND, THIRD), OWNERS) if ids.get(f"{owner} ARMO")]


def master(item):
    """Which master an item is in: the first suit plugin is 1, and so on. No two plugins give armor or loose parts the same ID."""
    with open(IDS) as f:
        ids = json.load(f)
    return next(n for n, o in enumerate(OWNERS, 1) if item in [*ids.get(f"{o} ARMO", {}).values(), *ids.get(f"{o} MISC", {}).values()])


def plugin(room, box, boxes):
    own = (1 + len(plugins())) << 24            # masters are Fallout4.esm and the suit plugins
    body = placed = b""
    for n, (name, items) in enumerate(boxes):
        data = field(b"EDID", zstring(f"GearTestSuits_Box{n + 1}")) + field(b"OBND", box["OBND"])
        data += field(b"FULL", zstring(name)) + field(b"MODL", box["MODL"]) + field(b"MODT", box["MODT"])
        data += field(b"COCT", struct.pack("<I", len(items)))
        for item, count in items:
            data += field(b"CNTO", struct.pack("<Ii", master(item) << 24 | item, count))
        data += field(b"DATA", struct.pack("<Bf", 2, 0.0))
        body += record(b"CONT", own | (BOX_ID + n), data)
        height = LOWEST + HIGH * (len(boxes) - n)
        placed += record(b"REFR", own | (PLACED_ID + n), field(b"NAME", struct.pack("<I", own | (BOX_ID + n)))
                         + field(b"DATA", struct.pack("<6f", *SPOT, height, 0.0, 0.0, FACING)))
    label = struct.pack("<I", ROOM)
    cell = record(b"CELL", ROOM, b"".join(field(k.encode(), v) for k, v in room))
    cell += group(label, 6, group(label, 9, placed))
    cell = group(struct.pack("<i", ROOM % 10), 2, group(struct.pack("<i", ROOM // 10 % 10), 3, cell))
    # boxes, references, the cell, 2 top groups and 4 around the references
    count = 2 * len(boxes) + 1 + 2 + 4
    return (header(["Fallout4.esm", *plugins()], count, PLACED_ID + len(boxes))
            + group(b"CONT", 0, body) + group(b"CELL", 0, cell))


def verify(path, boxes, suits=None):
    """Read the file back: record count, contents, and with --suits that every item exists."""
    p = esp.Plugin(path, NAME)
    assert p.light and p.masters == ["fallout4.esm", *(n.lower() for n in plugins())], p.masters
    start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
    assert sum(1 for _ in p.walk(start, len(p.buf))) == struct.unpack_from("<I", p.buf, 24 + 10)[0]
    found = []
    for sig, form, flags, off, size in p.records(("CONT",)):
        fields = list(esp.subs(p.data(flags, off, size)))
        items = [struct.unpack("<Ii", v) for k, v in fields if k == "CNTO"]
        assert all(i >> 24 == master(i & 0xFFFFFF) for i, _ in items)
        found.append((dict(fields)["FULL"].rstrip(b"\0").decode(), [(i & 0xFFFFFF, c) for i, c in items]))
    assert found == boxes
    if suits:
        have = set()
        for name, path in [(n, os.path.join(os.path.dirname(suits), n)) for n in plugins()]:
            other = esp.Plugin(path, name)
            have |= {other.key(r[1]) for r in other.records(("ARMO", "MISC"))}
        missing = [hex(i) for _, items in boxes for i, _ in items if (plugins()[master(i) - 1].lower(), i) not in have]
        if missing:
            raise SystemExit(f"{suits} lacks {', '.join(missing)}")
        print("every item is in", suits)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--room", required=True, help="a plugin that copies the range's cell, such as IronManKillhouse.esp")
    ap.add_argument("--box", required=True, help="a plugin whose first box lends its model, such as GearTestOutfits.esp")
    ap.add_argument("--suits", help="IronManSuits.esp, to check the items against")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    boxes = contents()
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, NAME)
    with open(path, "wb") as f:
        f.write(plugin(room_record(a.room), template(a.box), boxes))
    verify(path, boxes, a.suits)
    print(NAME, "written:", ", ".join(f"{n} ({len(i)} items)" for n, i in boxes))


if __name__ == "__main__":
    main()
