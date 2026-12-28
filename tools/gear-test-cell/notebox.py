"""A box in the range with holotapes and paper notes, as its own plugin.

    python notebox.py --data "<folder with Fallout4.esm>" --room IronManKillhouse.esp --box GearTestOutfits.esp --out ready

Only voice recordings are taken, so a holotape that plays static is a fault. A voice holotape plays
a scene of some quest; those whose quest runs from the start of the game come first.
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
TAPES, PAPER = 8, 8                 # voice holotapes and paper notes
VOICE = 1                           # NOTE type: 0 sound, 1 voice, 2 program, 3 terminal
SKIP = ("test", "debug", "delete", "unused", "dummy", "cut_")


def pick(path):
    """[(form ID, editor ID, kind)] from Fallout4.esm."""
    p = esp.Plugin(path, "Fallout4.esm")
    notes, books, scenes, running = [], [], {}, set()
    for sig, form, flags, off, size in p.records(("NOTE", "BOOK", "QUST")):
        if sig not in ("NOTE", "BOOK", "QUST", "SCEN") or form >> 24:
            continue        # a quest's scenes are stored under the quest's own group
        fields = dict(esp.subs(p.data(flags, off, size)))
        if sig == "SCEN":
            if "PNAM" in fields:
                scenes[form] = struct.unpack("<I", fields["PNAM"])[0]
            continue
        if sig == "QUST":
            if struct.unpack_from("<H", fields.get("DNAM", bytes(2)))[0] & 1:       # starts with the game
                running.add(form)
            continue
        edid = fields.get("EDID", b"").rstrip(b"\0").decode("cp1252")
        low = edid.lower()
        if any(word in low for word in SKIP) or "FULL" not in fields or flags & 0x20:
            continue
        if sig == "NOTE":
            if fields.get("DNAM") == bytes([VOICE]) and len(fields.get("SNAM", b"")) == 4:
                scene = struct.unpack("<I", fields["SNAM"])[0]
                if scene:
                    notes.append((form, edid, scene))
        elif "note" in low and not low.startswith("perkmag") and "DESC" in fields:
            books.append((form, edid, "paper note"))
    early = lambda n: scenes.get(n[2]) in running
    tapes = sorted(notes, key=lambda n: (not early(n), n[0]))[:TAPES]
    return ([(f, e, "holotape" if early((f, e, sc)) else "holotape, later quest") for f, e, sc in tapes]
            + sorted(books)[:PAPER])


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
    assert "holotape" in kinds and "paper note" in kinds, kinds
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
