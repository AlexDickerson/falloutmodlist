"""A box in the range with holotapes and paper notes, as its own plugin.

    python notebox.py --data "<folder with Fallout4.esm>" --room IronManKillhouse.esp --box GearTestOutfits.esp --out ready

Holotapes with a script of their own are all taken: playing one is what can move a quest on.
The list it prints says which is which.
"""
import argparse
import os
import struct

import esp
from build import ROOM, field, group, header, record, zstring
from suitbox import FACING, room_record, template

NAME = "GearTestNotes.esp"
BOX, PLACED = 0x800, 0x801
SPOT = (-150.0, -320.0, 40.0)       # under the suit boxes
PLAIN, PAPER = 5, 8                 # holotapes without a script, and paper notes
SKIP = ("test", "debug", "delete", "unused", "dummy", "cut_")


def pick(path):
    """[(form ID, editor ID, kind)] from Fallout4.esm."""
    p = esp.Plugin(path, "Fallout4.esm")
    scripted, plain, paper = [], [], []
    for sig, form, flags, off, size in p.records(("NOTE", "BOOK")):
        if sig not in ("NOTE", "BOOK") or form >> 24:
            continue
        fields = dict(esp.subs(p.data(flags, off, size)))
        edid = fields.get("EDID", b"").rstrip(b"\0").decode("cp1252")
        low = edid.lower()
        if any(word in low for word in SKIP) or "FULL" not in fields or flags & 0x20:
            continue
        if sig == "NOTE":
            (scripted if "VMAD" in fields else plain).append((form, edid, "holotape"))
        elif "note" in low and not low.startswith("perkmag") and "DESC" in fields:
            paper.append((form, edid, "paper note"))
    quest = [(f, e, "holotape with a script") for f, e, _ in sorted(scripted)]
    return quest + sorted(plain)[:PLAIN] + sorted(paper)[:PAPER]


def plugin(room, box, items):
    own = 1 << 24
    data = field(b"EDID", zstring("GearTestNotes_Box")) + field(b"OBND", box["OBND"])
    data += field(b"FULL", zstring("Notes and holotapes")) + field(b"MODL", box["MODL"]) + field(b"MODT", box["MODT"])
    data += field(b"COCT", struct.pack("<I", len(items)))
    data += b"".join(field(b"CNTO", struct.pack("<Ii", form, 1)) for form, _, _ in items)
    data += field(b"DATA", struct.pack("<Bf", 2, 0.0))
    placed = record(b"REFR", own | PLACED, field(b"NAME", struct.pack("<I", own | BOX))
                    + field(b"DATA", struct.pack("<6f", *SPOT, 0.0, 0.0, FACING)))
    label = struct.pack("<I", ROOM)
    cell = record(b"CELL", ROOM, b"".join(field(k.encode(), v) for k, v in room))
    cell += group(label, 6, group(label, 9, placed))
    cell = group(struct.pack("<i", ROOM % 10), 2, group(struct.pack("<i", ROOM // 10 % 10), 3, cell))
    # box, reference, cell, 2 top groups and 4 around the reference
    return (header(["Fallout4.esm"], 9, PLACED + 1)
            + group(b"CONT", 0, record(b"CONT", own | BOX, data)) + group(b"CELL", 0, cell))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--room", required=True, help="a plugin that copies the range's cell, such as IronManKillhouse.esp")
    ap.add_argument("--box", required=True, help="a plugin whose first box lends its model, such as GearTestOutfits.esp")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    items = pick(os.path.join(a.data, "Fallout4.esm"))
    kinds = [k for _, _, k in items]
    assert "holotape with a script" in kinds and "paper note" in kinds, kinds
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, NAME)
    with open(path, "wb") as f:
        f.write(plugin(room_record(a.room), template(a.box), items))
    p = esp.Plugin(path, NAME)
    start = 24 + struct.unpack_from("<I", p.buf, 4)[0]
    assert sum(1 for _ in p.walk(start, len(p.buf))) == struct.unpack_from("<I", p.buf, 24 + 10)[0]
    for form, edid, kind in items:
        print(f"{form:06X}  {kind:22}  {edid}")
    print(NAME, "written,", len(items), "items")


if __name__ == "__main__":
    main()
