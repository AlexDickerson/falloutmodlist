"""Build IronManKillhouse.esp from layout.py. See README.md.

python build.py --data "<folder with Fallout4.esm>" --out ready
"""
import argparse
import json
import math
import os
import shutil
import struct
import sys

import layout
import navmesh
from layout import M

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gear-test-cell"))
import esp  # noqa: E402

NAME = "IronManKillhouse.esp"
IDS = os.path.join(HERE, "ids.json")
OWN = 1 << 24                   # Fallout4.esm is the only master
FIRST_ID, LAST_ID = 0x800, 0xFFF

RANGE = 0x09BD2A                # DebugRange, the room of the gear test
NAVI = 0x000FF1
HALL_WALL, CEILING = 0x067994, 0x067A2A
WALL, HALF_WALL, CORNER = 0x084674, 0x084675, 0x0E13DE
OPENINGS = {"door": (0x1430BA, 48), "double": (0x1430BB, 96)}      # base, half the width of the gap
DOOR_LEAF = 0x01D92C
LIGHT, BUTTON = 0x0517B0, 0x06D13B
MARKER = 0x000034               # XMarkerHeading
LIGHTING = 0x047E10             # HighTechKitLightingTemplateBright: even light, for fair detection
STAY = 0x003641                 # DefaultStayAtEditorLocation: stand still until there is a fight
# (base, half size x, half size y, height)
PROPS = {"jersey": (0x001E02, 64, 24, 64), "crate": (0x0211F5, 26, 29, 51), "vault": (0x0BA592, 33, 34, 73),
         "cabinet": (0x049621, 20, 34, 106)}
KEEP_OFF = 8                    # how close to a wall the navmesh goes, as in Bethesda's own rooms
HALL_HEIGHT = 512

# Everything comes from the live enemy except its packages (5) and scripts (9).
FROM_ENEMY = 0x1FFF & ~(1 << 5 | 1 << 9 | 1 << 6)
DROP = {"FULL", "SHRT", "VMAD", "SNAM", "PKID", "NTRM", "DPLT", "LTPT", "LTPC", "TPLT", "TPTA"}


# ---------------------------------------------------------------- records

def field(sig, data=b""):
    if len(data) > 0xFFFF:
        return struct.pack("<4sHI", b"XXXX", 4, len(data)) + struct.pack("<4sH", sig, 0) + data
    return struct.pack("<4sH", sig, len(data)) + data


def zstring(text):
    return text.encode("cp1252") + b"\0"


def record(sig, form, data, flags=0):
    return struct.pack("<4sIIIIHH", sig, len(data), flags, form, 0, 131, 0) + data


def group(label, kind, body):
    label = label if isinstance(label, bytes) else struct.pack("<I", label)
    return struct.pack("<4sI4siII", b"GRUP", 24 + len(body), label, kind, 0, 0) + body


def scripts(name, props):
    """VMAD for one script. A Ref is an object property, a list of them an object array."""
    text = lambda t: struct.pack("<H", len(t)) + t.encode()
    obj = lambda form: struct.pack("<HhI", 0, -1, form)
    out = struct.pack("<hhH", 6, 2, 1) + text(name) + struct.pack("<BH", 0, len(props))
    for key, v in props:
        if isinstance(v, list):
            out += text(key) + bytes([11, 1]) + struct.pack("<I", len(v)) + b"".join(map(obj, v))
        elif isinstance(v, Ref):
            out += text(key) + bytes([1, 1]) + obj(v)
        else:
            out += text(key) + bytes([3, 1]) + struct.pack("<i", v)
    return field(b"VMAD", out)


class Ref(int):
    """A form ID, as opposed to a number."""


class Ids:
    """Permanent object IDs by name. Saves, logs and other plugins know things by ID."""

    def __init__(self):
        self.known, self.used = {}, set()
        if os.path.exists(IDS):
            with open(IDS) as f:
                self.known = json.load(f)

    def __call__(self, name):
        assert name not in self.used, name
        self.used.add(name)
        if name not in self.known:
            self.known[name] = max(self.known.values(), default=FIRST_ID - 1) + 1
            assert self.known[name] <= LAST_ID, "out of IDs"
        return Ref(OWN | self.known[name])

    def save(self):
        with open(IDS, "w", newline="\n") as f:
            json.dump(self.known, f, indent=0)


# ---------------------------------------------------------------- the plan

def units(v):
    n = round(v * M)
    return n


def wall_parts(walls=layout.WALLS):
    """[(base, x, y, quarter turns)] and the solid boxes [(x0, y0, x1, y1, height)]."""
    parts, solid = [], []
    for x0, y0, x1, y1, openings in walls:
        along_x = y0 == y1
        assert along_x or x0 == x1
        at, end = (x0, x1) if along_x else (y0, y1)
        gaps = {s: kind for kind, s in openings}
        assert len(gaps) == len(openings)
        turn = 0 if along_x else 1
        place = lambda v: (units(v), units(y0)) if along_x else (units(x0), units(v))

        def box(a, b):
            c = units(y0 if along_x else x0)
            solid.append((a, c - 8, b, c + 8, 256) if along_x else (c - 8, a, c + 8, b, 256))

        # Every wall reaches 8 units past its ends, so that corners and T joints close.
        start = units(at) - 8
        while at < end:
            if at in gaps:
                base, half = OPENINGS[gaps.pop(at)]
                parts.append((base, *place(at + 1), turn))
                box(start, units(at + 1) - half)
                start = units(at + 1) + half
                at += 2
            elif at + 2 <= end and not any(at < g < at + 2 for g in gaps):
                parts.append((WALL, *place(at + 1), turn))
                at += 2
            else:       # the half wall lies on the -x side of its pivot
                parts.append((HALF_WALL, *place(at + 1 if along_x else at), turn))
                at += 1
        assert at == end and not gaps, f"openings don't fit in wall {(x0, y0, x1, y1)}"
        box(start, units(end) + 8)
    return parts, solid


def free_corners(walls=layout.WALLS):
    """Outer corners where exactly two walls end at a right angle: (x, y, sx, sy), with the
    notch on the (sx, sy) side."""
    ends = {}
    for x0, y0, x1, y1, _ in walls:
        for p, d in (((x0, y0), (x1 > x0, y1 > y0)), ((x1, y1), (-(x1 > x0), -(y1 > y0)))):
            ends.setdefault(p, []).append(d)
    hits = lambda p: sum(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for x0, y0, x1, y1, _ in walls)
    return [(*p, -sum(d[0] for d in ds), -sum(d[1] for d in ds)) for p, ds in sorted(ends.items())
            if len(ds) == 2 and hits(p) == 2 and ds[0][0] * ds[1][0] + ds[0][1] * ds[1][1] == 0]


def button_spots():
    return [("Killhouse: send in raiders", 0.6, 8.2, ("Team", 1)), ("Killhouse: send in Gunners", 0.6, 9.4, ("Team", 2)),
            ("Killhouse: clear everyone out", 0.6, 10.6, ("Team", 0)), ("Go to the gear range", 0.6, 11.8, "range")]


def plan():
    """Everything solid, for the navmesh and for check.py."""
    parts, solid = wall_parts()
    for kind, x, y, turn in layout.COVER:
        _, hx, hy, h = PROPS[kind]
        if turn % 2:
            hx, hy = hy, hx
        solid.append((units(x) - hx, units(y) - hy, units(x) + hx, units(y) + hy, h))
    for _, x, y, _ in button_spots():
        solid.append((units(x) - 24, units(y) - 24, units(x) + 24, units(y) + 24, 87))
    return parts, solid


def make_navmesh(solid):
    k = KEEP_OFF
    area = (k, k, units(layout.HALL[0]) - k, units(layout.HALL[1]) - k)
    grown = [(a - k, b - k, c + k, d + k, h) for a, b, c, d, h in solid]
    return navmesh.build(area, grown, [(units(x), units(y)) for x, y in layout.WAYPOINTS], ceiling=float(HALL_HEIGHT))


# ---------------------------------------------------------------- the plugin

def enemy_record(form, name, enemy, layout_fields):
    data = field(b"EDID", zstring(name))
    for sig, raw in layout_fields:
        if sig in DROP or sig == "EDID":
            continue
        if sig == "ACBS":
            raw = bytearray(raw)
            struct.pack_into("<H", raw, 14, FROM_ENEMY)
        elif sig == "RNAM":             # the template fields sit right before the race
            data += field(b"TPLT", struct.pack("<I", enemy))
            data += field(b"TPTA", struct.pack("<13I", *(enemy if FROM_ENEMY >> i & 1 else 0 for i in range(13))))
        data += field(sig.encode(), bytes(raw))
        if sig == "AIDT":
            data += field(b"PKID", struct.pack("<I", STAY))
    return record(b"NPC_", form, data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="folder with the game's Fallout4.esm")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    base = esp.Plugin(os.path.join(a.data, "Fallout4.esm"), "Fallout4.esm")
    fields = lambda r: list(esp.subs(base.data(*r[2:])))
    text = lambda f: f[0][1].rstrip(b"\0").decode("cp1252")
    wanted = {e for names in layout.GROUPS.values() for e in names}
    enemies, cell_fields, button = {}, None, None
    for r in base.records(("NPC_",)):
        f = fields(r)
        if f and f[0][0] == "EDID" and text(f) in wanted:
            enemies[text(f)] = (r[1], f)
    for r in base.records(("CELL",)):
        if r[0] == "CELL" and r[1] == RANGE:
            cell_fields = fields(r)
    for r in base.records(("ACTI",)):
        if r[1] == BUTTON:
            button = fields(r)
    for r in base.records(("STAT",)):
        f = dict(esp.subs(base.data(*r[2:])))
        if f.get("EDID") == b"IndBldShellInMidFlrOnlyBg01\0":
            floor = r[1]                # 512 x 512, the floor of the gear range
    assert enemies.keys() == wanted and cell_fields and button

    ids = Ids()
    # First, so that the numbers other plugins and logs use stay easy to find.
    cell, arrival, mesh_id = ids("cell"), ids("arrival marker"), ids("navmesh")
    door, hub = ids("house door"), ids("controller")
    actors = {g: [ids(f"{g} {i}") for i in range(len(layout.SPOTS))] for g in layout.GROUPS}
    range_marker, hub_base = ids("range marker"), ids("controller base")

    def placed(form, base_form, x, y, z=0.0, heading=0.0, extra=b"", sig=b"REFR", flags=0):
        return record(sig, form, field(b"NAME", struct.pack("<I", base_form)) + extra
                      + field(b"DATA", struct.pack("<6f", x, y, z, 0.0, 0.0, math.radians(heading))), flags)

    PERSISTENT, START_OFF = 0x400, 0x800
    persistent = [placed(arrival, MARKER, *(units(v) for v in layout.ARRIVAL[:2]), 0.0, layout.ARRIVAL[2], flags=PERSISTENT),
                  placed(door, DOOR_LEAF, *(units(v) for v in layout.HOUSE_DOOR), 0.0, 270, flags=PERSISTENT),
                  placed(hub, hub_base, units(0.6), units(12.5), 0.0, flags=PERSISTENT)]
    npcs, table = b"", ["reference ID,group,room,where,copies"]
    for g, names in layout.GROUPS.items():
        assert len(names) == len(layout.SPOTS)
        kinds = {}
        for name in sorted(set(names)):
            form, f = enemies[name]
            kinds[name] = ids("npc " + name)
            npcs += enemy_record(kinds[name], "IronManKillhouse_" + name, form, f)
        for i, (name, (room, x, y, heading)) in enumerate(zip(names, layout.SPOTS)):
            persistent.append(placed(actors[g][i], kinds[name], units(x), units(y), 0.0, heading, sig=b"ACHR",
                                     flags=PERSISTENT | START_OFF))
            table.append(f"xx{actors[g][i] & 0xFFFFFF:06X},{g},{room},{'house' if i < layout.IN_HOUSE else 'outpost'},{name}")

    # Buttons share a model but each has its own name, so each has its own base record.
    keep = {s: v for s, v in button if s in ("OBND", "MODL", "MODT", "PNAM", "FNAM")}

    def button_base(key, name, props):
        data = field(b"EDID", zstring("IronManKillhouse_" + key)) + scripts("IronManKillhouseButton", props)
        data += field(b"OBND", keep["OBND"]) + field(b"FULL", zstring(name)) + field(b"MODL", keep["MODL"])
        data += field(b"MODT", keep["MODT"]) + field(b"PNAM", keep["PNAM"]) + field(b"FNAM", keep["FNAM"])
        form = ids("button base " + key)
        return form, record(b"ACTI", form, data)

    acti = record(b"ACTI", hub_base, field(b"EDID", zstring("IronManKillhouse_Controller"))
                  + scripts("IronManKillhouse", [("Raiders", actors["raider"]), ("Gunners", actors["gunner"]),
                                                 ("InHouse", layout.IN_HOUSE), ("HouseDoor", door)])
                  + field(b"OBND", bytes(12)) + field(b"FNAM", bytes(2)))
    temporary = []
    for i, (name, x, y, does) in enumerate(button_spots()):
        props = [("Destination", range_marker)] if does == "range" else [("Killhouse", hub), does]
        form, rec = button_base(f"Button{i}", name, props)
        acti += rec
        temporary.append(placed(ids(f"button {i}"), form, units(x), units(y), 0.0, 90))
    to_killhouse, rec = button_base("RangeButton", "Go to the killhouse", [("Destination", arrival)])
    acti += rec

    parts, solid = plan()
    for i, (form, x, y, turn) in enumerate(parts):
        temporary.append(placed(ids(f"wall {i}"), form, x, y, 0.0, 90 * turn))
    turns = {(1, 1): 180, (1, -1): 270, (-1, -1): 0, (-1, 1): 90}     # the cap fills -8..0 on both axes
    for i, (x, y, sx, sy) in enumerate(free_corners()):
        temporary.append(placed(ids(f"corner {i}"), CORNER, units(x), units(y), 0.0, turns[sx, sy]))
    for i, (kind, x, y, turn) in enumerate(layout.COVER):
        temporary.append(placed(ids(f"cover {i}"), PROPS[kind][0], units(x), units(y), 0.0, 90 * turn))
    w, h = (units(v) for v in layout.HALL)
    for x in range(256, w + 256, 512):
        for y in range(256, h + 256, 512):
            temporary.append(placed(ids(f"floor {x} {y}"), floor, x, y))
    for x in range(128, w, 256):
        for y in range(128, h, 256):
            temporary.append(placed(ids(f"ceiling {x} {y}"), CEILING, x, y, HALL_HEIGHT - 224.0))
    for x in range(128, w, 256):        # hall walls stand 112 from their pivot and face it
        temporary.append(placed(ids(f"south {x}"), HALL_WALL, x, 112, 0.0, 270))
        temporary.append(placed(ids(f"north {x}"), HALL_WALL, x, h - 112, 0.0, 90))
    for y in range(128, h, 256):
        temporary.append(placed(ids(f"west {y}"), HALL_WALL, 112, y, 0.0, 0))
        temporary.append(placed(ids(f"east {y}"), HALL_WALL, w - 112, y, 0.0, 180))
    for x in range(320, w, 640):
        for y in range(320, h, 640):
            temporary.append(placed(ids(f"light {x} {y}"), LIGHT, x, y, 430.0, extra=field(b"XRDS", struct.pack("<f", 800.0))))

    mesh = make_navmesh(solid)
    temporary.append(record(b"NAVM", mesh_id, field(b"NVNM", navmesh.write(mesh, cell)) + field(b"MNAM")))
    x0, y0, z0, x1, y1, z1 = mesh["bounds"]
    # Vanilla has one such line per navmesh. This one stands alone, with no links or doors.
    info = struct.pack("<II3ffIIIBIII", mesh_id, 0, (x0 + x1) / 2, (y0 + y1) / 2, 0.0, 0.0, 0, 0, 0, 0,
                       navmesh.CRC_NAVMESH, 0, cell)
    navi = record(b"NAVI", NAVI, field(b"NVER", struct.pack("<I", 15)) + field(b"NVMI", info))

    def cell_group(form, data, kept, loose):
        children = group(form, 6, (group(form, 8, b"".join(kept)) if kept else b"") + group(form, 9, b"".join(loose)))
        number = form & 0xFFFFFF
        return number % 10, number // 10 % 10, record(b"CELL", form, data) + children

    own = b"".join(field(k.encode(), v) for k, v in (
        ("EDID", zstring("IronManKillhouse")), ("FULL", zstring("Killhouse")), ("DATA", b"\1\0"),
        ("XCLL", dict(cell_fields)["XCLL"]), ("LTMP", struct.pack("<I", LIGHTING)),
        ("XCLW", dict(cell_fields)["XCLW"]), ("XCIM", dict(cell_fields)["XCIM"])))
    # The range's own record, named as GearTest.esp names it, so neither plugin undoes the other.
    there = b"".join(field(k.encode(), zstring("Gear Test Range") if k == "FULL" else v) for k, v in cell_fields)
    cells = [cell_group(cell, own, persistent, temporary),
             cell_group(RANGE, there, [placed(range_marker, MARKER, -496, -424, flags=PERSISTENT)],
                        [placed(ids("range button"), to_killhouse, -380, -320)])]
    body = b""
    for block in sorted({c[0] for c in cells}):
        subs = b"".join(group(sub, 3, b"".join(c[2] for c in cells if c[:2] == (block, sub)))
                        for sub in sorted({c[1] for c in cells if c[0] == block}))
        body += group(block, 2, subs)

    blob = group(b"ACTI", 0, acti) + group(b"NPC_", 0, npcs) + group(b"CELL", 0, body) + group(b"NAVI", 0, navi)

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

    head = field(b"HEDR", struct.pack("<fII", 1.0, count(0, len(blob)), LAST_ID + 1)) + field(b"CNAM", zstring("Iron Man"))
    head += field(b"SNAM", zstring("Dev only: a room to test enemy AI. Built by tools/killhouse."))
    head += field(b"MAST", zstring("Fallout4.esm")) + field(b"DATA", bytes(8))
    os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
    with open(os.path.join(a.out, NAME), "wb") as f:
        f.write(record(b"TES4", 0, head, 0x200) + blob)     # light plugin
    for name in ("IronManKillhouse.pex", "IronManKillhouseButton.pex"):
        shutil.copyfile(os.path.join(HERE, "scripts", name), os.path.join(a.out, "Scripts", name))
    with open(os.path.join(a.out, "enemies.csv"), "w", newline="") as f:
        f.write("\n".join(table) + "\n")
    ids.save()
    print(NAME, len(persistent) + len(temporary) + 1, "placed,", len(mesh["triangles"]), "navmesh triangles,",
          len(mesh["cover"]), "cover edges,", len(ids.known), "IDs used")


if __name__ == "__main__":
    main()
