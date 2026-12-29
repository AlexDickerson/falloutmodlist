"""Build GearTestRange.esp: a 250 m firing range and a vendor. See README.md.

python longrange.py --killhouse "<IronManKillhouse.esp>" --out ready

The vanilla record layouts and IDs come from the killhouse plugin, so no game files are needed.
"""
import argparse
import os
import struct
import sys

import esp
from pex import CALL, CAST, JMP, JMPF, JMPT, STATIC, Name, resolve, script

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "killhouse"))
from build import Ref, field, group, record, zstring  # noqa: E402

NAME = "GearTestRange.esp"
OWN = 1 << 24                       # Fallout4.esm is the only master
METRE = 70                          # game units
FIRE = 384                          # x of the barriers distances are measured from
LENGTH, WIDTH, HEIGHT = 17920, 1024, 512
DISTANCES = (10, 25, 50, 100, 150, 200, 220, 240)     # bullets are removed at about 229 m

RANGE_ROOM = 0x09BD2A               # DebugRange
FLOOR, CEILING, HALL_WALL = 0x024744, 0x067A2A, 0x067994
LIGHT, MARKER, JERSEY, CRATE = 0x0517B0, 0x000034, 0x001E02, 0x0211F5
STAY = 0x01CC29                     # stay at editor location, no combat
CAPS = 0x00000F
SANCTUARY_MARKER = 0x072A48         # the base game's map marker, so travel lands where the game would put you
STOCK = [(CAPS, 1000),              # few caps, so that selling much tests the short-vendor question
         (0x01F276, 500), (0x01F66B, 500), (0x01F66A, 500), (0x01F279, 100), (0x01F278, 500), (0x01F673, 200),
         (0x023736, 20), (0x023742, 10), (0x004822, 2), (0x04F46A, 1), (0x07B9C6, 1), (0x0787D3, 1)]
PERSISTENT, FULL_LOD = 0x400, 0x10000


def pex_file(name, parent, functions, temps):
    out = []
    for fn, params, code in functions:
        out.append((fn, params, temps, resolve([c if isinstance(c, str) else c + (1,) for c in code])))
    return script(name, parent, out, name + ".psc", "ironman", "ironman")


def meter_script():
    """IronManRangeMeter.psc, as instructions."""
    me, none, flag, health, av, num, text, form, distance = (Name(n) for n in (
        "self", "::nonevar", "::temp0", "::temp1", "::temp2", "::temp3", "::temp4", "::temp5", "::temp6"))
    lost = Name("::temp7")
    call = lambda fn, *args, to=none: (CALL, [Name(fn), me, to], list(args))
    FSUB, FDIV, FADD, GT, JOIN = 0x04, 0x08, 0x02, 0x12, 0x1B
    timer = call("StartTimer", 0.3, 0)
    return pex_file("IronManRangeMeter", "Actor", [
        ("OnInit", [], [timer]),
        ("OnLoad", [], [timer]),
        ("OnTimer", [("aiTimerID", "Int")], [
            call("Is3DLoaded", to=flag), (JMPF, [flag, "end"], None),     # OnLoad starts it again
            call("IsDead", to=flag), (JMPT, [flag, "again"], None),
            (STATIC, [Name("game"), Name("GetForm"), form], [0x2D4]),     # Health
            (CAST, [av, form], None),
            call("GetBaseValue", av, to=lost),
            call("GetValue", av, to=health),
            (FSUB, [lost, lost, health], None),
            (GT, [flag, lost, 0.5], None), (JMPF, [flag, "again"], None),
            call("RestoreValue", av, lost),
            call("GetPositionX", to=distance),
            (FSUB, [distance, distance, float(FIRE)], None),
            (FDIV, [distance, distance, float(METRE)], None),
            (FADD, [distance, distance, 0.5], None),
            (CAST, [num, distance], None),
            (CAST, [text, num], None),
            (JOIN, [text, text, " m: "], None),
            (FADD, [lost, lost, 0.5], None),
            (CAST, [num, lost], None),
            (CAST, [Name("::temp8"), num], None),
            (JOIN, [text, text, Name("::temp8")], None),
            (JOIN, [text, text, " damage"], None),
            (STATIC, [Name("debug"), Name("Notification"), none], [text]),
            "again", timer,
            "end",
        ]),
    ], [("::temp0", "Bool"), ("::temp1", "Float"), ("::temp2", "ActorValue"), ("::temp3", "Int"),
        ("::temp4", "String"), ("::temp5", "Form"), ("::temp6", "Float"), ("::temp7", "Float"),
        ("::temp8", "String"), ("::nonevar", "None")])


def button_script():
    """IronManRangeButton.psc, as instructions."""
    none, flag, player, link, actor, count, form = (Name(n) for n in (
        "::nonevar", "::temp0", "::temp1", "::temp2", "::temp3", "::temp4", "::temp5"))
    me, who = Name("self"), Name("akActionRef")
    on = lambda obj, fn, *args, to=none: (CALL, [Name(fn), obj, to], list(args))
    CMP_EQ, LT, NOT = 0x0F, 0x10, 0x0A
    return pex_file("IronManRangeButton", "ObjectReference", [
        ("OnActivate", [("akActionRef", "ObjectReference")], [
            (STATIC, [Name("game"), Name("GetPlayer"), player], []),
            (CAST, [link, player], None),                # the game compares only the same types
            (CMP_EQ, [flag, who, link], None), (JMPF, [flag, "end"], None),
            on(me, "GetLinkedRef", None, to=link),
            (CAST, [actor, link], None),
            (CAST, [flag, actor], None), (JMPT, [flag, "trade"], None),
            on(player, "MoveTo", link, 0.0, 0.0, 0.0, True),
            (JMP, ["end"], None),
            "trade",
            (STATIC, [Name("game"), Name("GetForm"), form], [CAPS]),
            on(player, "GetItemCount", form, to=count),
            (LT, [flag, count, 2000], None), (JMPF, [flag, "open"], None),
            on(player, "AddItem", form, 2000, True),
            "open", on(actor, "ShowBarterMenu"),
            "end",
        ]),
    ], [("::temp0", "Bool"), ("::temp1", "Actor"), ("::temp2", "ObjectReference"), ("::temp3", "Actor"),
        ("::temp4", "Int"), ("::temp5", "Form"), ("::nonevar", "None")])


def travel_script():
    """IronManTravelButton.psc, as instructions."""
    none, flag, player, link = (Name(n) for n in ("::nonevar", "::temp0", "::temp1", "::temp2"))
    who, CMP_EQ = Name("akActionRef"), 0x0F
    return pex_file("IronManTravelButton", "ObjectReference", [
        ("OnActivate", [("akActionRef", "ObjectReference")], [
            (STATIC, [Name("game"), Name("GetPlayer"), player], []),
            (CAST, [link, player], None),                # the game compares only the same types
            (CMP_EQ, [flag, who, link], None), (JMPF, [flag, "end"], None),
            (CALL, [Name("GetLinkedRef"), Name("self"), link], [None]),
            (STATIC, [Name("game"), Name("FastTravel"), none], [link]),
            "end",
        ]),
    ], [("::temp0", "Bool"), ("::temp1", "Actor"), ("::temp2", "ObjectReference"), ("::nonevar", "None")])


def vmad(name):
    return field(b"VMAD", struct.pack("<hhHH", 6, 2, 1, len(name)) + name.encode() + struct.pack("<BH", 0, 0))


def vmad2(*names):
    body = b"".join(struct.pack("<H", len(n)) + n.encode() + struct.pack("<BH", 0, 0) for n in names)
    return field(b"VMAD", struct.pack("<hhH", 6, 2, len(names)) + body)


def npc(form, edid, name, template, layout, scripts, faction=None):
    """A passive actor with `template`'s race, stats and looks, and nothing that fights."""
    # Template flags kept: traits, stats, spells, model, attack data, keywords.
    keep = 1 << 0 | 1 << 1 | 1 << 3 | 1 << 6 | 1 << 11 | 1 << 12
    data = field(b"EDID", zstring(edid)) + (vmad2(*scripts) if scripts else b"")
    for sig, raw in layout:
        if sig in ("EDID", "VMAD", "TPLT", "TPTA", "SNAM", "PKID", "COCT", "CNTO", "FULL", "SHRT"):
            continue
        if sig == "DOFT" and faction is None:
            continue                    # targets wear nothing, so only the damage itself is measured
        if sig == "ACBS":
            raw = bytearray(raw)
            struct.pack_into("<I", raw, 0, struct.unpack_from("<I", raw)[0] | 8)     # respawns
            struct.pack_into("<H", raw, 14, struct.unpack_from("<H", raw, 14)[0] & keep)
        elif sig == "AIDT":
            raw = bytes(2) + raw[2:5] + bytes(len(raw) - 5)     # unaggressive, cowardly, helps nobody
        elif sig == "RNAM":
            flags = struct.unpack_from("<H", dict(layout)["ACBS"], 14)[0] & keep
            data += field(b"TPLT", struct.pack("<I", template))
            data += field(b"TPTA", struct.pack("<13I", *(template if flags >> i & 1 else 0 for i in range(13))))
        elif sig == "DATA":
            data += field(b"FULL", zstring(name))
        data += field(sig.encode(), bytes(raw))
        if sig == "ACBS" and faction:
            data += field(b"SNAM", struct.pack("<Ib", faction, 0))
        if sig == "AIDT":
            data += field(b"PKID", struct.pack("<I", STAY))
    return record(b"NPC_", form, data)


def open_air(xcll):
    """The room's fog is up to 70 % thick from 43 m. Own fog, clip and light fade values, far away."""
    out = bytearray(xcll)
    inherits = struct.unpack_from("<I", out, 88)[0]        # which values come from the lighting template
    assert len(out) == 136 and inherits == 0x4E0, "lighting layout changed"
    struct.pack_into("<ff", out, 12, 20000.0, 60000.0)     # fog near, far
    struct.pack_into("<f", out, 32, 60000.0)               # clip distance
    struct.pack_into("<fff", out, 76, 0.0, 30000.0, 40000.0)   # fog max (none), light fade begin, end
    struct.pack_into("<I", out, 88, inherits & ~(0x80 | 0x400))    # keep our clip and light fade
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--killhouse", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    src = esp.Plugin(a.killhouse, "IronManKillhouse.esp")
    fields = lambda r: list(esp.subs(src.data(*r[2:])))
    named = {}
    for r in src.records(("NPC_", "ACTI", "CELL")):
        if r[0] != "REFR":
            f = fields(r)
            if f and f[0][0] == "EDID":
                named[r[0], f[0][1].rstrip(b"\0").decode()] = (r[1], f)
    layout = named["NPC_", "IronManKillhouse_EncRaider02"][1]
    template = struct.unpack("<I", dict(layout)["TPLT"])[0]
    button = dict(named["ACTI", "IronManKillhouse_RangeButton"][1])
    hall = dict(named["CELL", "IronManKillhouse"][1])
    there_id, there = named["CELL", "Gear Test Range"] if ("CELL", "Gear Test Range") in named else (None, None)
    if there is None:
        there = next(f for form, f in named.values() if form == RANGE_ROOM)

    counter = [0x800]

    def new():
        counter[0] += 1
        return Ref(OWN | (counter[0] - 1))

    # Fixed order: the cell and its arrival marker first, so their numbers never move.
    cell, arrival, back = new(), new(), new()
    faction, chest_base, chest, vendor_base, vendor = new(), new(), new(), new(), new()

    def placed(form, base, x, y, z=0.0, heading=0.0, sig=b"REFR", flags=0, link=None):
        data = field(b"NAME", struct.pack("<I", base))
        if link:
            data += field(b"XLKR", struct.pack("<II", 0, link))
        data += field(b"DATA", struct.pack("<6f", x, y, z, 0.0, 0.0, heading * 3.14159265 / 180))
        return record(sig, form, data, flags)

    fact = record(b"FACT", faction, field(b"EDID", zstring("GearTestRange_VendorFaction"))
                  + field(b"DATA", struct.pack("<I", 0x4000)) + field(b"CRVA", bytes(12))
                  + field(b"VENC", struct.pack("<I", chest))
                  # open 0-24, any distance, buys stolen, trades everything not on a (missing) list
                  + field(b"VENV", struct.pack("<HHHHBBBB", 0, 24, 0, 0, 1, 1, 1, 0)))
    cont = record(b"CONT", chest_base, field(b"EDID", zstring("GearTestRange_Stock"))
                  + field(b"OBND", button["OBND"]) + field(b"FULL", zstring("Range vendor stock"))
                  + field(b"COCT", struct.pack("<I", len(STOCK)))
                  + b"".join(field(b"CNTO", struct.pack("<II", i, n)) for i, n in STOCK)
                  + field(b"DATA", bytes(5)))

    acti, temporary, persistent = b"", [], []

    def push_button(label, x, y, link, script_name="IronManRangeButton"):
        nonlocal acti
        base = new()
        data = field(b"EDID", zstring(f"GearTestRange_Button{base & 0xFFF:03X}")) + vmad(script_name)
        data += field(b"OBND", button["OBND"]) + field(b"FULL", zstring(label))
        for k in ("MODL", "MODT", "PNAM", "FNAM"):
            data += field(k.encode(), button[k])
        acti += record(b"ACTI", base, data)
        return placed(new(), base, x, y, 0.0, 270, link=link)

    npcs = npc(vendor_base, "GearTestRange_Vendor", "Range vendor", template, layout, [], faction)
    persistent.append(placed(arrival, MARKER, 160, 512, 0, 90, flags=PERSISTENT))
    persistent.append(placed(chest, chest_base, -200, 512, 0, flags=PERSISTENT))       # behind the back wall
    persistent.append(placed(vendor, vendor_base, 200, 900, 0, 180, b"ACHR", PERSISTENT))
    temporary.append(push_button("Trade with the range vendor", 200, 790, vendor))

    lanes = []
    for i, metres in enumerate(DISTANCES):
        base = new()
        npcs += npc(base, f"GearTestRange_Target{metres}", f"Target, {metres} m", template, layout,
                    ["IronManRangeTarget", "IronManRangeMeter"])
        x, y = FIRE + metres * METRE, 64 + 128 * i
        persistent.append(placed(new(), base, x, y, 0, 270, b"ACHR", PERSISTENT | FULL_LOD))
        lanes.append((metres, x, y))
    for i in range(len(DISTANCES)):                                   # the firing line
        temporary.append(placed(new(), JERSEY, FIRE - 24, 64 + 128 * i, 0, 90))
    for metres in range(25, 251, 25):                                 # south wall: one crate every 25 m, two every 100
        for level in range(2 if metres % 100 == 0 else 1):
            temporary.append(placed(new(), CRATE, FIRE + metres * METRE, 980, 51.0 * level, flags=FULL_LOD))

    for x in range(256, LENGTH, 512):
        for y in range(256, WIDTH, 512):
            temporary.append(placed(new(), FLOOR, x, y, flags=FULL_LOD))
    for x in range(128, LENGTH, 256):
        for y in range(128, WIDTH, 256):
            temporary.append(placed(new(), CEILING, x, y, HEIGHT - 224.0, flags=FULL_LOD))
        temporary.append(placed(new(), HALL_WALL, x, 112, 0, 270, flags=FULL_LOD))
        temporary.append(placed(new(), HALL_WALL, x, WIDTH - 112, 0, 90, flags=FULL_LOD))
    for y in range(128, WIDTH, 256):
        temporary.append(placed(new(), HALL_WALL, 112, y, 0, 0, flags=FULL_LOD))
        temporary.append(placed(new(), HALL_WALL, LENGTH - 112, y, 0, 180, flags=FULL_LOD))
    for x in range(320, LENGTH, 640):
        temporary.append(record(b"REFR", new(), field(b"NAME", struct.pack("<I", LIGHT))
                                + field(b"XRDS", struct.pack("<f", 800.0))
                                + field(b"DATA", struct.pack("<6f", x, 512, 430.0, 0, 0, 0))))

    temporary.append(push_button("Back to the gear range", 60, 300, back))
    to_range = push_button("Go to the long range and vendor", -36, -320, arrival)

    to_sanctuary = push_button("Go to Sanctuary", 80, -320, SANCTUARY_MARKER, "IronManTravelButton")

    def cell_group(form, data, kept, loose):
        children = group(form, 6, (group(form, 8, b"".join(kept)) if kept else b"") + group(form, 9, b"".join(loose)))
        n = form & 0xFFFFFF
        return n % 10, n // 10 % 10, record(b"CELL", form, data) + children

    own = b"".join(field(k.encode(), v) for k, v in (
        ("EDID", zstring("IronManLongRange")), ("FULL", zstring("Long range")), ("DATA", hall["DATA"]),
        ("XCLL", open_air(hall["XCLL"])), ("LTMP", hall["LTMP"]), ("XCLW", hall["XCLW"]), ("XCIM", hall["XCIM"])))
    cells = [cell_group(cell, own, persistent, temporary),
             cell_group(RANGE_ROOM, b"".join(field(k.encode(), v) for k, v in there),
                        [placed(back, MARKER, -496, -424, flags=PERSISTENT)], [to_range, to_sanctuary])]
    body = b""
    for block in sorted({c[0] for c in cells}):
        inner = b"".join(group(sub, 3, b"".join(c[2] for c in cells if c[:2] == (block, sub)))
                         for sub in sorted({c[1] for c in cells if c[0] == block}))
        body += group(block, 2, inner)

    blob = (group(b"FACT", 0, fact) + group(b"ACTI", 0, acti) + group(b"CONT", 0, cont)
            + group(b"NPC_", 0, npcs) + group(b"CELL", 0, body))

    def count(at, end):
        n = 0
        while at < end:
            size = struct.unpack_from("<I", blob, at + 4)[0]
            n += 1
            if blob[at:at + 4] == b"GRUP":
                n += count(at + 24, at + size)
                at += size
            else:
                at += 24 + size
        return n

    assert counter[0] <= 0x1000, "too many records for a light plugin"
    head = field(b"HEDR", struct.pack("<fII", 1.0, count(0, len(blob)), counter[0]))
    head += field(b"CNAM", zstring("AlexDickerson"))
    head += field(b"SNAM", zstring("Dev only: long firing range and vendor. Built by tools/gear-test-cell/longrange.py."))
    head += field(b"MAST", zstring("Fallout4.esm")) + field(b"DATA", bytes(8))
    os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
    with open(os.path.join(a.out, NAME), "wb") as f:
        f.write(record(b"TES4", 0, head, 0x200) + blob)
    for name, data in (("IronManRangeMeter", meter_script()), ("IronManRangeButton", button_script()),
                       ("IronManTravelButton", travel_script())):
        with open(os.path.join(a.out, "Scripts", name + ".pex"), "wb") as f:
            f.write(data)
    check(os.path.join(a.out, NAME), lanes)


def check(path, lanes):
    """Read the plugin back: every link to an own record resolves, and the lanes are clear."""
    p = esp.Plugin(path, NAME)
    records, refs = {}, []
    for r in p.records(("FACT", "ACTI", "CONT", "NPC_", "CELL")):
        records[r[1]] = (r[0], dict(esp.subs(p.data(*r[2:]))))
    for sig, f in records.values():
        for key, at in (("NAME", 0), ("XLKR", 4), ("VENC", 0), ("TPLT", 0), ("SNAM", 0)):
            if key in f and (key != "SNAM" or sig == "NPC_"):
                form = struct.unpack_from("<I", f[key], at)[0]
                assert form >> 24 == 0 or form in records, (sig, key, hex(form))
        if sig in ("REFR", "ACHR"):
            refs.append((sig, struct.unpack("<I", f["NAME"])[0], struct.unpack_from("<3f", f["DATA"])))
    for metres, x, y in lanes:
        in_way = [r for r in refs if r[0] == "ACHR" and r[2][1] == y and FIRE < r[2][0] < x]
        assert not in_way and x < LENGTH - 200, metres
    print(os.path.basename(path), os.path.getsize(path), "bytes,", len(records), "records,",
          len(lanes), "targets at", ", ".join(str(m) for m, _, _ in lanes), "m")


if __name__ == "__main__":
    main()
