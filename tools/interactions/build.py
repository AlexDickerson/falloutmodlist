"""Build IronManInteractions.esp: one hidden perk whose entries are the prompts of the Interactions plugin.

usage: build.py [Data folder of the mod]

The number of an entry is what it does, see Prompt in f4se/plugins/ui/interactions/src/Rules.h; keep both in step.
Conditions here are the ones the game can answer by itself. The plugin adds what kind of thing each prompt is for,
and gives the player the perk, so without the DLL nothing shows.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.join(HERE, "..", "..", "f4se", "plugins", "interactions", "data", "Interactions")
PLUGIN = "IronManInteractions.esp"
PERK = 0x01000800
PLAYER = 0x14
TAIL = struct.pack("<IHH", 0, 131, 0)

# Functions, by the numbers in the game's own list.
LOCKED, VALUE, DEAD, SLEEPING, SERVICES, SNEAKING, COMBAT, TEAMMATE, KEYWORD, BLEEDING, SCENE, HOSTILE = \
    5, 14, 46, 49, 255, 286, 289, 453, 560, 580, 590, 719
NO_ACTIVATION, WORKSHOP, ANIMAL, CREATURE, PLAYER_OWNED = 0x1CD02B, 0x054BA7, 0x013798, 0x013795, 0x00033C
EQUAL, GREATER, OR = 0x00, 0x40, 0x01


def field(sig, data):
    return sig.encode() + struct.pack("<H", len(data)) + data


def text(sig, value):
    return field(sig, value.encode("ascii") + b"\0")


def group(sig, body):
    return b"GRUP" + struct.pack("<I", 24 + len(body)) + sig.encode() + bytes(12) + body


def condition(function, value=0.0, param=0, compare=EQUAL):
    return field("CTDA", struct.pack("<B3xfHxxIIIIi", compare, value, function, param, 0, 0, 0, -1))


BLOCKED = condition(KEYWORD, param=NO_ACTIVATION)
AWAKE = condition(DEAD) + condition(SCENE) + condition(BLEEDING) + condition(HOSTILE, param=PLAYER)
CALM = condition(COMBAT) + condition(SLEEPING)
PERSON = condition(KEYWORD, param=ANIMAL) + condition(KEYWORD, param=CREATURE)
MINE = condition(TEAMMATE, 1.0, compare=EQUAL | OR) + condition(VALUE, 0.0, PLAYER_OWNED, GREATER | OR)

# label, priority (the highest gets the first button), conditions on the player, conditions on the target
ENTRIES = [
    ("Equip", 0, b"", BLOCKED),
    ("Eat", 0, b"", BLOCKED),
    ("Drink", 0, b"", BLOCKED),
    ("Use", 0, b"", BLOCKED),
    ("Take", 0, b"", BLOCKED),
    ("Equip", 0, b"", BLOCKED + condition(LOCKED) + condition(KEYWORD, param=WORKSHOP)),
    ("Trade", 10, condition(SNEAKING), BLOCKED + AWAKE + CALM + PERSON + condition(SERVICES, 1.0)),
    ("Inventory", 5, condition(SNEAKING), BLOCKED + AWAKE + MINE),
]


def entry(number, label, priority, owner, target):
    tabs = b"".join(field("PRKC", bytes([tab])) + conditions for tab, conditions in enumerate((owner, target)) if conditions)
    return (field("PRKE", bytes([2, 0, priority])) + field("DATA", bytes([0x0E, 0x09, 2])) + tabs
            + field("EPFT", b"\4") + field("EPFB", struct.pack("<H", number)) + text("EPF2", label)
            + field("EPF3", bytes(2)) + field("PRKF", b""))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else MOD
    body = (text("EDID", "IronMan_Interactions") + text("FULL", "Interactions") + field("DESC", b"\0")
            + field("DATA", bytes([0, 0, 1, 0, 1]))     # no trait, level 0, one rank, not playable, hidden
            + b"".join(entry(i, *e) for i, e in enumerate(ENTRIES)))
    perk = b"PERK" + struct.pack("<III", len(body), 0, PERK) + TAIL + body
    header = (field("HEDR", struct.pack("<fII", 1.0, 2, 0x801)) + text("CNAM", "Iron Man")
              + text("MAST", "Fallout4.esm") + field("DATA", bytes(8)))
    with open(os.path.join(out, PLUGIN), "wb") as f:
        f.write(b"TES4" + struct.pack("<III", len(header), 0x200, 0) + TAIL + header + group("PERK", perk))
    print(PLUGIN, len(ENTRIES), "entries")


if __name__ == "__main__":
    main()
