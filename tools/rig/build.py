"""Build IronManRig.esp and Rig_Layouts.txt: the rigs, the pouch that can be sewn on, and how much each rig holds.

usage: build.py [Data folder of the mod]
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.join(HERE, "..", "..", "f4se", "plugins", "rig", "data", "Rig")
PLUGIN = "IronManRig.esp"
OWN = 0x01000000

# Biped slot 59. Of the list's armor only the hidden tier armor of our own enemies uses it (IronManArmorTiers.esp).
# It is no body part that armor covers, so a rig goes over any armor.
SLOT = 1 << (59 - 30)

# form, editor ID, name, model on the ground, icon transform, value, weight, then
# magazine pouches, Stimpaks, consumable pouches, pouches that can be added, grenades
RIGS = [
    (0x800, "IronMan_Rig_Scavenger", "Scavenger's chest rig", "Armor\\Raider04\\HarnessGO.nif", 0x186DDF, 60, 2.0, 4, 2, 1, 1, 2),
    (0x801, "IronMan_Rig_Patrol", "Patrol chest rig", "Clothes\\Cait\\BandolierGO.nif", 0, 250, 3.0, 6, 3, 2, 2, 3),
    (0x802, "IronMan_Rig_Assault", "Assault chest rig", "Armor\\RaiderModArmor\\LiteTorsoGO.nif", 0x2490BD, 700, 4.5, 8, 4, 3, 3, 4),
]
POUCH = (0x803, "IronMan_RigPouch", "Rig pouch", "Props\\MilitaryAmmoBag.nif", 0x23EA01, 40, 0.3)
HUMAN_RACE, TYPE_ARMOR = 0x013746, 0x0F4AE9

TAIL = struct.pack("<IHH", 0, 131, 0)


def field(sig, data):
    return sig.encode() + struct.pack("<H", len(data)) + data


def text(sig, value):
    return field(sig, value.encode("ascii") + b"\0")


def record(sig, form, body):
    return sig.encode() + struct.pack("<III", len(body), 0, OWN | form) + TAIL + body


def group(sig, body):
    return b"GRUP" + struct.pack("<I", 24 + len(body)) + sig.encode() + bytes(12) + body


def rig(form, edid, name, model, icon, value, weight, *_):
    return record("ARMO", form, text("EDID", edid) + field("OBND", struct.pack("<6h", -14, -16, -4, 14, 16, 6))
                  + (field("PTRN", struct.pack("<I", icon)) if icon else b"")
                  + text("FULL", name) + text("MOD2", model)
                  + field("BOD2", struct.pack("<I", SLOT)) + field("RNAM", struct.pack("<I", HUMAN_RACE))
                  + field("KSIZ", struct.pack("<I", 1)) + field("KWDA", struct.pack("<I", TYPE_ARMOR))
                  + field("DESC", b"\0")
                  # no armor addon, so it doesn't show on the body
                  + field("DATA", struct.pack("<ifI", value, weight, 0)) + field("FNAM", bytes(8)))


def pouch(form, edid, name, model, icon, value, weight):
    return record("MISC", form, text("EDID", edid) + field("OBND", struct.pack("<6h", -7, -8, 0, 7, 8, 6))
                  + field("PTRN", struct.pack("<I", icon)) + text("FULL", name) + text("MODL", model)
                  + field("DATA", struct.pack("<if", value, weight)))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else MOD
    header = (field("HEDR", struct.pack("<fII", 1.0, len(RIGS) + 1 + 2, 0x804)) + text("CNAM", "Iron Man")
              + text("MAST", "Fallout4.esm") + field("DATA", bytes(8)))
    plugin = (b"TES4" + struct.pack("<III", len(header), 0x200, 0) + TAIL + header
              + group("ARMO", b"".join(rig(*r) for r in RIGS)) + group("MISC", pouch(*POUCH)))
    with open(os.path.join(out, PLUGIN), "wb") as f:
        f.write(plugin)

    path = os.path.join(out, "F4SE", "Plugins", "Rig_Layouts.txt")
    with open(path, "w", newline="\r\n") as f:
        f.write("# What each rig holds. Made by tools/rig/build.py; edits here work too, after a restart of the game.\n"
                "# plugin|form ID|magazine pouches|Stimpaks|consumable pouches|pouches that can be added|grenades (20 at most of each)\n"
                "# Any armor can be a rig. The order is from the simplest to the best: the first is what a new character gets.\n")
        for form, _, _, _, _, _, _, *numbers in RIGS:
            f.write("|".join([PLUGIN, f"{form:06X}", *map(str, numbers)]) + "\n")
    print(f"{PLUGIN}: {len(RIGS)} rigs, {len(plugin)} bytes, md5 {hashlib.md5(plugin).hexdigest()}")


if __name__ == "__main__":
    main()
