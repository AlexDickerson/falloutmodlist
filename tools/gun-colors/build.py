"""Builds "Iron Man - Gun Colors" (prototype): colors for the MWII M4's standard M-LOK handguard, Ruger Fade Pro
stock and standard grip.

    python -B build.py --material <Barrel.BGSM> --stock-material <StockL.BGSM> --grip-material <Pgrip.BGSM>
                       --records <IronManAttachmentNames.esp> --out <mod folder>

Nothing of the gun mod's textures is copied or changed. Each color is a material that points at the same textures
and turns on the engine's greyscale-to-palette lookup: the diffuse's green channel picks a texel of our own small
table. On the handguard green alone separates the tan paint (44 and up) from the black hardware (under 40). Stock and
grip are black polymer all over (median green about 38), so their whole range takes the color, except bright lettering.
Each color is an attachment in a slot that only its part offers.
The stock's and grip's records are read from the plugin that has the winning version and get only the slot added.
Needs IronManHandguards.esp. Player guns only: nothing puts a color on a spawned gun."""
import argparse
import os
import struct
import zlib

import bgsm

PLUGIN = "IronManGunColors.esp"
MASTERS = ["Fallout4.esm", "TacticalReload.esm", "MWIIM4.esp", "IronManSharedFurniture.esp", "IronManHandguards.esp"]
M4_KEYWORD = 0x02000002                   # MNAM of the M4's attachments
HANDGUARD_KEYWORD = 0x04000800            # ap_IM_Handguard
STANDARD_HANDGUARD = 0x04000801
# ids are saved in people's games: add at the end, never reorder
KEYWORD_ID, SWAP_ID, COLOR_ID, RECIPE_ID = 0x800, 0x810, 0x820, 0x840
TAN_GREEN = 84                            # median green of the handguard's tan paint
CUT_LOW, CUT_HIGH = 39, 43                # handguard hardware below, paint above, a blend between
LETTERS_LOW, LETTERS_HIGH = 60, 70        # polymer: brighter than this is lettering and stays neutral
GREY = (60, 63, 67)
# key, name, paint color (sRGB); None is the factory finish. Ids follow the order: add at the end.
COLORS = [("factory", "Factory Tan", None), ("black", "Black", (38, 38, 40)),
          ("olive", "Olive", (74, 77, 52)), ("grey", "Grey", GREY)]
POLYMER = [("factory", "Factory Black", None), ("black", "Black", (38, 38, 40)),
           ("olive", "Olive", (74, 77, 52)), ("grey", "Grey", GREY), ("tan", "Tan", (105, 92, 77))]
ROWS = 8                                  # each color takes two rows of the table, so filtering can't mix them
# Stock and grip: ids of keyword, swaps, colors, recipes (saved in people's games, never change), the part's record in
# MWIIM4.esp, the material it swaps, and the median green of that material's diffuse
PARTS = [dict(key="stock", title="Stock", keyword=0x801, swaps=0x850, colors=0x860, recipes=0x870, record=0x000094,
              material="WarfightersWorkshop\\MWIIM4\\Stocks\\StockL.BGSM", median=39),
         dict(key="grip", title="Grip", keyword=0x802, swaps=0x880, colors=0x890, recipes=0x8A0, record=0x000049,
              material="WarfightersWorkshop\\MWIIM4\\Pgrip.BGSM", median=37)]
HANDGUARD = dict(key="handguard", title="Handguard", keyword=KEYWORD_ID, swaps=SWAP_ID, colors=COLOR_ID,
                 recipes=RECIPE_ID, material="WarfightersWorkshop\\MWIIM4\\Barrel.BGSM")


def lin(v):
    v /= 255
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def srgb(v):
    v = min(max(v, 0), 1)
    return round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))


def texel(g, rgb, median=None):
    """The table's color for this green of the diffuse. median: of a polymer part; None: the handguard."""
    shade = lin(g) / lin(median or TAN_GREEN)
    painted = [srgb(lin(c) * shade) for c in rgb]
    if median:
        keep = min(max((g - LETTERS_LOW) / (LETTERS_HIGH - LETTERS_LOW), 0), 1)
    else:
        keep = 1 - min(max((g - CUT_LOW) / (CUT_HIGH - CUT_LOW), 0), 1)
    return [round(keep * g + (1 - keep) * c) for c in painted]


def table(colors, median=None):
    """A 256 wide BGRA .dds: column = the diffuse's green, rows = colors."""
    pixels = b""
    for row in range(ROWS):
        rgb = colors[row // 2] if row // 2 < len(colors) else colors[-1]
        for g in range(256):
            out = texel(g, rgb, median)
            pixels += bytes((out[2], out[1], out[0], 255))
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x100F, ROWS, 256, 1024, 0, 1)
    head += struct.pack("<2I4s5I", 32, 0x41, b"\0\0\0\0", 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    head += struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    return head + pixels


def sub(t, x):
    return t.encode() + struct.pack("<H", len(x)) + x


def z(text):
    return text.encode("cp1252") + b"\0"


def u32(*v):
    return struct.pack("<%dI" % len(v), *v)


def record(sig, form, body):
    return sig.encode() + struct.pack("<IIIIHH", len(body), 0, form, 0, 131, 0) + body


def group(sig, records):
    body = b"".join(records)
    return b"GRUP" + struct.pack("<I4sIII", 24 + len(body), sig.encode(), 0, 0, 0) + body


def omod_data(attach_point, slots, properties):
    """includes, properties, two flags, form type, rank, tier, attach point, slots, items, property list"""
    return (u32(0, len(properties)) + b"\0\0WEAP\0\0" + u32(attach_point, len(slots), *slots, 0)
            + b"".join(properties))


def add_material_swap(swap):
    # value type form id + int, function ADD, property 89 (material swaps), value, unused, step
    return struct.pack("<B3xB3xH2xIIf", 4, 2, 89, swap, 0, 0.0)


def subrecords(data):
    pos = 0
    while pos < len(data):
        sig, size = data[pos:pos + 4].decode("latin1"), struct.unpack_from("<H", data, pos + 4)[0]
        yield sig, data[pos + 6:pos + 6 + size]
        pos += 6 + size


def read_records(path, wanted):
    """The OMOD records of these MWIIM4.esp ids as this plugin has them, and the plugin's masters."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 24 + struct.unpack_from("<I", data, 4)[0]
    masters = [v[:-1].decode("cp1252") for s, v in subrecords(data[24:pos]) if s == "MAST"]
    mwii = [m.lower() for m in masters].index("mwiim4.esp") << 24
    found = {}
    while pos < len(data):
        size = struct.unpack_from("<I", data, pos + 4)[0]
        if data[pos + 8:pos + 12] == b"OMOD":
            p = pos + 24
            while p < pos + size:
                length, flags, form = struct.unpack_from("<III", data, p + 4)
                if form - mwii in wanted:
                    body = data[p + 24:p + 24 + length]
                    found[form - mwii] = list(subrecords(zlib.decompress(body[4:]) if flags & 0x40000 else body))
                p += 24 + length
        pos += size
    if missing := set(wanted) - set(found):
        raise SystemExit(f"{path} has no record for {', '.join(f'{m:06X}' for m in missing)} of MWIIM4.esp")
    return masters + [os.path.basename(path)], found


def map_forms(subs, form, slot):
    """The record with every form id passed through form(), and slot (already final) added to the slots it offers."""
    out = b""
    for s, v in subs:
        if s in ("MNAM", "LNAM"):
            v = u32(*(form(x) for x in struct.unpack(f"<{len(v) // 4}I", v)))
        elif s == "DATA":
            includes, properties = struct.unpack_from("<II", v)
            attach, count = struct.unpack_from("<II", v, 16)
            slots = struct.unpack_from(f"<{count}I", v, 24)
            pos = 24 + 4 * count
            assert struct.unpack_from("<I", v, pos)[0] == 0, "a record with items isn't handled"
            pos += 4
            body = v[:16] + u32(form(attach), count + 1, *map(form, slots), slot, 0)
            for _ in range(includes):
                body += u32(form(struct.unpack_from("<I", v, pos)[0])) + v[pos + 4:pos + 7]
                pos += 7
            for _ in range(properties):
                entry = bytearray(v[pos:pos + 24])
                if entry[0] in (4, 6):            # form id and int or float
                    entry[12:16] = u32(form(struct.unpack_from("<I", entry, 12)[0]))
                body += bytes(entry)
                pos += 24
            assert pos == len(v), "unexpected data after the properties"
            v = body
        elif s not in ("EDID", "FULL", "DESC", "MODL", "MODT"):
            raise SystemExit(f"a part's record has a {s}, which this doesn't know")
        out += sub(s, v)
    return out


def plugin(records=None):
    """records: what read_records returned. Without it, only the handguard's colors are built."""
    masters, used = list(MASTERS), []
    if records:
        theirs, found = records

        def name_of(x):
            return theirs[min(x >> 24, len(theirs) - 1)]

        used = [p for p in PARTS if p["record"] in found]
        for part in used:                   # collect the masters that the records point into
            map_forms(found[part["record"]], lambda x: masters.append(name_of(x)) or 0 if x and name_of(x).lower()
                      not in [m.lower() for m in masters] else 0, 0)
        if theirs[-1].lower() not in [m.lower() for m in masters]:
            masters.append(theirs[-1])      # so that ours loads after it
    own, lower = len(masters) << 24, [m.lower() for m in masters]
    groups = {"KYWD": [], "MSWP": [], "OMOD": [], "COBJ": []}

    def colors(part, choices):
        keyword = own | part["keyword"]
        key_, title = part["key"], part["title"]
        groups["KYWD"].append(record("KYWD", keyword, sub("EDID", z(f"ap_IM_{title}Color")) + sub("FULL", z(f"{title} Color"))
                                     + sub("TNAM", u32(2))))
        for n, (key, name, rgb) in enumerate(choices):
            made = own | (part["colors"] + n)
            properties = []
            if rgb:
                swap = own | (part["swaps"] + n)
                groups["MSWP"].append(record("MSWP", swap, sub("EDID", z(f"IM_swap_{title}_{key}")) + sub("BNAM", z(part["material"]))
                                             + sub("SNAM", z(f"IronMan\\Recolor\\{key_}_{key}.bgsm"))))
                properties.append(add_material_swap(swap))
            groups["OMOD"].append(record("OMOD", made, sub("EDID", z(f"IM_{title}Color_{key}")) + sub("FULL", z(name))
                                         + sub("DATA", omod_data(keyword, (), properties)) + sub("MNAM", u32(M4_KEYWORD))))
            groups["COBJ"].append(record("COBJ", own | (part["recipes"] + n), sub("EDID", z(f"IM_co_{title}Color_{key}"))
                                         + sub("DESC", z("")) + sub("CNAM", u32(made)) + sub("INTV", struct.pack("<HH", 1, 0))))

    # the standard handguard, as IronManHandguards has it, with the color slot added
    old_slots = (0x02000030, 0x02000033, 0x02000019)
    guard = (sub("EDID", z("IM_Handguard_standard")) + sub("FULL", z("M-LOK Handguard"))
             + sub("MODL", z("IronManHandguards\\mwiim4_handguard_standard.nif"))
             + sub("DATA", omod_data(HANDGUARD_KEYWORD, (*old_slots, own | KEYWORD_ID), []))
             + sub("MNAM", u32(M4_KEYWORD)) + sub("LNAM", u32(0x04000820)))
    groups["OMOD"].append(record("OMOD", STANDARD_HANDGUARD, guard))
    colors(HANDGUARD, COLORS)
    for part in used:
        def form(x):
            return (lower.index(name_of(x).lower()) << 24 | x & 0xFFFFFF) if x else 0
        body = map_forms(records[1][part["record"]], form, own | part["keyword"])
        groups["OMOD"].append(record("OMOD", lower.index("mwiim4.esp") << 24 | part["record"], body))
        colors(part, POLYMER)

    total = sum(map(len, groups.values()))
    head = sub("HEDR", struct.pack("<fiI", 1.0, total + len(groups), 0x900)) + sub("CNAM", z("Claude"))
    head += sub("SNAM", z("Colors for parts of the MWII M4 (prototype). Built by tools/gun-colors."))
    for m in masters:
        head += sub("MAST", z(m)) + sub("DATA", bytes(8))
    out = b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head
    return out + b"".join(group(sig, records_) for sig, records_ in groups.items())


def materials(original, choices=COLORS):
    """color key -> material bytes. original: the gun mod's material, read at build time."""
    out = {}
    painted = [c for c in choices if c[2]]
    for n, (key, _, _) in enumerate(painted):
        m = bgsm.read(original)
        m["palette"] = True
        m["palette_scale"] = (2 * n + 1) / ROWS
        out[key] = m
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--material", required=True, help="the handguard's Barrel.BGSM")
    ap.add_argument("--stock-material", required=True)
    ap.add_argument("--grip-material", required=True)
    ap.add_argument("--records", required=True, help="the plugin with the winning stock and grip records")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    mats = os.path.join(a.out, "materials", "IronMan", "Recolor")
    textures = os.path.join(a.out, "textures", "IronMan", "Recolor")
    os.makedirs(mats, exist_ok=True)
    os.makedirs(textures, exist_ok=True)
    built = [(HANDGUARD, COLORS, a.material, None)]
    built += [(p, POLYMER, f, p["median"]) for p, f in zip(PARTS, (a.stock_material, a.grip_material))]
    for part, choices, source, median in built:
        with open(source, "rb") as f:
            original = f.read()
        lut = f"{part['key']}_lut.dds"
        for key, m in materials(original, choices).items():
            m["greyscale"] = z(f"IronMan/Recolor/{lut}")
            with open(os.path.join(mats, f"{part['key']}_{key}.bgsm"), "wb") as g:
                g.write(bgsm.write(m))
        with open(os.path.join(textures, lut), "wb") as f:
            f.write(table([c[2] for c in choices if c[2]], median))
    with open(os.path.join(a.out, PLUGIN), "wb") as f:
        f.write(plugin(read_records(a.records, [p["record"] for p in PARTS])))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
