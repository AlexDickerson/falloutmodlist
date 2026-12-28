"""Builds "Iron Man - Gun Colors" (prototype): colors for the MWII M4's standard M-LOK handguard.

    python -B build.py --material <the gun mod's Barrel.BGSM> --out <mod folder>

Nothing of the gun mod's textures is copied or changed. Each color is a material that points at the same textures
and turns on the engine's greyscale-to-palette lookup: the diffuse's green channel picks a texel of our own small
table. On this handguard green alone separates the tan paint (44 and up) from the black hardware (under 40).
The color is an attachment in a slot that only the standard handguard offers.
Needs IronManHandguards.esp. Player guns only: nothing puts a color on a spawned gun."""
import argparse
import os
import struct

import bgsm

PLUGIN = "IronManGunColors.esp"
MASTERS = ["Fallout4.esm", "TacticalReload.esm", "MWIIM4.esp", "IronManSharedFurniture.esp", "IronManHandguards.esp"]
OWN = len(MASTERS) << 24
M4_KEYWORD = 0x02000002                   # MNAM of the M4's attachments
HANDGUARD_KEYWORD = 0x04000800            # ap_IM_Handguard
STANDARD_HANDGUARD = 0x04000801
# ids are saved in people's games: add at the end, never reorder
KEYWORD_ID, SWAP_ID, COLOR_ID, RECIPE_ID = 0x800, 0x810, 0x820, 0x840
MATERIAL = "WarfightersWorkshop\\MWIIM4\\Barrel.BGSM"
TAN_GREEN = 84                            # median green of the tan paint
CUT_LOW, CUT_HIGH = 39, 43                # hardware below, paint above, a blend between
# key, name, paint color (sRGB); None is the factory finish
COLORS = [("factory", "Factory Tan", None), ("black", "Black", (38, 38, 40)),
          ("olive", "Olive", (74, 77, 52)), ("grey", "Grey", (80, 83, 87))]
ROWS = 8                                  # each color takes two rows of the table, so filtering can't mix them


def lin(v):
    v /= 255
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def srgb(v):
    v = min(max(v, 0), 1)
    return round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))


def table(colors):
    """A 256 wide BGRA .dds: column = the diffuse's green, rows = colors."""
    pixels = b""
    for row in range(ROWS):
        rgb = colors[row // 2] if row // 2 < len(colors) else colors[-1]
        for g in range(256):
            mix = min(max((g - CUT_LOW) / (CUT_HIGH - CUT_LOW), 0), 1)
            shade = lin(g) / lin(TAN_GREEN)
            out = [round((1 - mix) * g + mix * srgb(lin(c) * shade)) for c in rgb]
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


def plugin():
    keyword = OWN | KEYWORD_ID
    groups = {"KYWD": [record("KYWD", keyword, sub("EDID", z("ap_IM_HandguardColor")) + sub("FULL", z("Handguard Color"))
                             + sub("TNAM", u32(2)))],
              "MSWP": [], "OMOD": [], "COBJ": []}
    # the standard handguard, as IronManHandguards has it, with the color slot added
    old_slots = (0x02000030, 0x02000033, 0x02000019)
    guard = (sub("EDID", z("IM_Handguard_standard")) + sub("FULL", z("M-LOK Handguard"))
             + sub("MODL", z("IronManHandguards\\mwiim4_handguard_standard.nif"))
             + sub("DATA", omod_data(HANDGUARD_KEYWORD, (*old_slots, keyword), []))
             + sub("MNAM", u32(M4_KEYWORD)) + sub("LNAM", u32(0x04000820)))
    groups["OMOD"].append(record("OMOD", STANDARD_HANDGUARD, guard))
    for n, (key, name, rgb) in enumerate(COLORS):
        made = OWN | (COLOR_ID + n)
        properties = []
        if rgb:
            swap = OWN | (SWAP_ID + n)
            groups["MSWP"].append(record("MSWP", swap, sub("EDID", z(f"IM_swap_Handguard_{key}"))
                                         + sub("BNAM", z(MATERIAL)) + sub("SNAM", z(f"IronMan\\Recolor\\handguard_{key}.bgsm"))))
            properties.append(add_material_swap(swap))
        groups["OMOD"].append(record("OMOD", made, sub("EDID", z(f"IM_HandguardColor_{key}")) + sub("FULL", z(name))
                                     + sub("DATA", omod_data(keyword, (), properties)) + sub("MNAM", u32(M4_KEYWORD))))
        groups["COBJ"].append(record("COBJ", OWN | (RECIPE_ID + n), sub("EDID", z(f"IM_co_HandguardColor_{key}"))
                                     + sub("DESC", z("")) + sub("CNAM", u32(made)) + sub("INTV", struct.pack("<HH", 1, 0))))
    total = sum(map(len, groups.values()))
    head = sub("HEDR", struct.pack("<fiI", 1.0, total + len(groups), 0x900)) + sub("CNAM", z("Claude"))
    head += sub("SNAM", z("Colors for the MWII M4's M-LOK handguard (prototype). Built by tools/gun-colors."))
    for m in MASTERS:
        head += sub("MAST", z(m)) + sub("DATA", bytes(8))
    out = b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head
    return out + b"".join(group(sig, records) for sig, records in groups.items())


def materials(original):
    """color key -> material bytes. original: the gun mod's material, read at build time."""
    out = {}
    for n, (key, _, rgb) in enumerate(c for c in COLORS if c[2]):
        m = bgsm.read(original)
        m["palette"] = True
        m["greyscale"] = z("IronMan/Recolor/handguard_lut.dds")
        m["palette_scale"] = (2 * n + 1) / ROWS
        out[key] = bgsm.write(m)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--material", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    mats = os.path.join(a.out, "materials", "IronMan", "Recolor")
    textures = os.path.join(a.out, "textures", "IronMan", "Recolor")
    os.makedirs(mats, exist_ok=True)
    os.makedirs(textures, exist_ok=True)
    with open(a.material, "rb") as f:
        for key, data in materials(f.read()).items():
            with open(os.path.join(mats, f"handguard_{key}.bgsm"), "wb") as g:
                g.write(data)
    with open(os.path.join(textures, "handguard_lut.dds"), "wb") as f:
        f.write(table([c[2] for c in COLORS if c[2]]))
    with open(os.path.join(a.out, PLUGIN), "wb") as f:
        f.write(plugin())
    print("wrote", a.out)


if __name__ == "__main__":
    main()
