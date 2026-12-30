"""Builds IronManNewGuns.esp: new gun mods brought to the list's rules. So far the FN Five-seveN (Nexus 77872)
and the AN-94 (Nexus 51615).

    python -I build.py --mods <folder with the unpacked gun mods> --live <live-plugin snapshot>
                       --data <Fallout 4 Data> --out <folder>

The further guns are described in guns.py.

The authors' files are not changed and no record is added: the plugin only overrides. The gun mods have to load before
prp.esp, so that PRP keeps the cells the author touched.
"""
import argparse
import hashlib
import os
import re
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import casings  # noqa: E402
import guns as more  # noqa: E402

ap = argparse.ArgumentParser()
for name in ("mods", "live", "data", "out"):
    ap.add_argument("--" + name, required=True)
args = ap.parse_args()

F4 = "fallout4.esm"
MUNITIONS = "munitions - an ammo expansion.esl"
# ESM and ESL first, then the others, in load order
MASTERS = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm",
           "DLCworkshop03.esm", "DLCNukaWorld.esm", "Unofficial Fallout 4 Patch.esp", "PPF.esm", "TacticalReload.esm",
           "Munitions - An Ammo Expansion.esl", "Munitions - Advanced Calibers.esp", "FN57.esp", "MWAN94.esp",
           *(m["plugin"] for m in more.MODS), more.GRENADES, "WeaponBalance.esp", "SelectFire.esp", "prp.esp"]
INDEX = {m.lower(): i for i, m in enumerate(MASTERS)}

AMMO_57, AMMO_545 = (MUNITIONS, 0x717), (MUNITIONS, 0x7A2)
SIDEARM = ("weaponbalance.esp", 0x900)
AUTOMATIC_SOUND = (F4, 0x0A191C)
FEATURED, UNSCRAPPABLE = (F4, 0x1B3FAC), (F4, 0x1CC46A)
SELECT_AUTO, SELECT_BURST, BURST_2 = (("selectfire.esp", i) for i in (0x802, 0x803, 0x812))
# the keywords IronManGunBuilds puts on its spawn builds (if_tmp_*)
TEMPLATE_KEYWORDS = tuple((F4, i) for i in (0xCF793, 0xCF797, 0xD9C98, 0x1642A6, 0x1642A7))

ZOOM_FOV = 49
VALUE_PROP, WEIGHT_PROP, DAMAGE_PROP = 29, 30, 28


class File:
    def __init__(self, path):
        self.path = path
        self.p = esp.Plugin(path, os.path.basename(path))
        with open(path, "rb") as f:
            self.md5 = hashlib.md5(f.read()).hexdigest()

    def record(self, sig, owner, object_id):
        """(flags, subrecords) of one record, also inside cells."""
        for top, pos, size in self.p.groups():
            if top not in (sig, "CELL" if sig == "REFR" else sig):
                continue
            for rec in self.p.walk(pos + 24, pos + size):
                if rec[0] == sig and self.p.key(rec[1]) == (owner, object_id):
                    return rec[2], list(esp.subs(self.p.data(rec[2], rec[3], rec[4])))
        raise SystemExit(f"{self.p.display}: no {sig} {owner} {object_id:X}")

    def all(self, sig):
        for s, form, flags, at, size in self.p.records((sig,)):
            yield self.p.key(form), flags, list(esp.subs(self.p.data(flags, at, size)))


def new_id(key):
    if key is None:
        return 0
    return INDEX[key[0]] << 24 | key[1]


def pack(key):
    return struct.pack("<I", new_id(key))


# ---------- form IDs ----------
SINGLE = {"PTRN", "ETYP", "BIDS", "BAMT", "YNAM", "ZNAM", "INRD", "NNAM", "INAM", "LNAM", "WAMD", "WZMD", "BNAM",
          "MODS", "FIMD", "XEZN", "XLRL", "XEMI", "XLYR", "LTMP", "XLCN", "XCAS", "XCMO", "XCIM", "NAME"}
ARRAYS = {"KWDA", "APPR", "MNAM", "FNAM", "XPRI", "LNAM_LIST"}
PAIRS = {"FVPA", "CVPA", "DAMA"}
DNAM_FORMS = (0, 40, 44, 73, 77, 81, 85, 89, 93, 97, 101)


def move(src, raw):
    return pack(src.p.key(struct.unpack("<I", raw)[0]))


def array(src, data, step=4):
    return b"".join(move(src, data[i:i + 4]) + data[i + 4:i + step] for i in range(0, len(data), step))


def omod_data(src, data):
    d = bytearray(data)
    includes, count = struct.unpack_from("<II", d)
    slots = struct.unpack_from("<I", d, 20)[0]
    items = struct.unpack_from("<I", d, 24 + 4 * slots)[0]  # block of (id, value) pairs
    put = [16] + [24 + 4 * i for i in range(slots)]
    at = 24 + 4 * slots + 4 + 8 * items
    put += [at + 7 * i for i in range(includes)]
    at += 7 * includes
    assert len(d) == at + 24 * count, (len(d), at, count)
    for i in range(count):
        if d[at + 24 * i] in (4, 6):  # form ID value
            put.append(at + 24 * i + 12)
    for o in put:
        d[o:o + 4] = move(src, bytes(d[o:o + 4]))
    return bytes(d)


def vmad(src, data):
    """Object properties of attached scripts (object format 2). Anything else is refused."""
    d = bytearray(data)
    version, fmt, scripts = struct.unpack_from("<hhH", d)
    assert version == 6 and fmt == 2
    pos = 6
    for _ in range(scripts):
        pos += 2 + struct.unpack_from("<H", d, pos)[0] + 1
        props = struct.unpack_from("<H", d, pos)[0]
        pos += 2
        for _ in range(props):
            pos += 2 + struct.unpack_from("<H", d, pos)[0]
            kind = d[pos]
            assert kind == 1, kind
            pos += 2
            d[pos + 4:pos + 8] = move(src, bytes(d[pos + 4:pos + 8]))
            pos += 8
    return bytes(d)


def remap(src, sig, subs):
    out = []
    for s, d in subs:
        if s == "FULL" and src.p.localized:
            d = src.p.text(d).encode("cp1252") + b"\0"
            assert len(d) > 1, "missing string"
        elif s == "VMAD":
            d = vmad(src, d)
        elif s == "DNAM" and sig == "WEAP":
            d = bytearray(d)
            for o in DNAM_FORMS:
                d[o:o + 4] = move(src, bytes(d[o:o + 4]))
            d = bytes(d)
        elif s == "FNAM" and sig == "WEAP":
            d = d[:29] + move(src, d[29:33]) + d[33:]
        elif s == "CRDT":
            d = d[:8] + move(src, d[8:12])
        elif s == "DATA" and sig == "OMOD":
            d = omod_data(src, d)
        elif s == "OBTS" and sig == "WEAP":
            d = bytearray(d)
            includes, props = struct.unpack_from("<II", d)
            assert props == 0
            keywords = d[15]
            at = 16 + 4 * keywords + 2
            for o in [16 + 4 * i for i in range(keywords)] + [at + 7 * i for i in range(includes)]:
                d[o:o + 4] = move(src, bytes(d[o:o + 4]))
            d = bytes(d)
        elif s == "XOWN":
            d = move(src, d[:4]) + d[4:]
        elif s == "XCRI":
            meshes, words = struct.unpack_from("<II", d)
            at = 8 + 4 * meshes
            assert len(d) == at + 4 * words
            d = d[:at] + array(src, d[at:], 8)
        elif s in PAIRS:
            d = array(src, d, 8)
        elif s in ARRAYS:
            d = array(src, d)
        elif s in SINGLE:
            assert len(d) == 4, (sig, s)
            d = move(src, d)
        out.append((s, d))
    return out


# ---------- writing ----------
def sub(sig, data):
    if len(data) > 0xFFFF:
        return b"XXXX" + struct.pack("<HI", 4, len(data)) + sig.encode() + b"\0\0" + data
    return sig.encode("latin1") + struct.pack("<H", len(data)) + data


def record(sig, key, subs, flags=0):
    body = b"".join(sub(s, d) for s, d in subs)
    return struct.pack("<4sIIIIHH", sig.encode(), len(body), flags & ~0x40000, new_id(key), 0, 131, 0) + body


def group(label, kind, data):
    return struct.pack("<4sIIiIHH", b"GRUP", len(data) + 24, label, kind, 0, 0, 0) + data


def replace(subs, sig, data):
    i = next(i for i, (s, _) in enumerate(subs) if s == sig)
    subs[i] = (sig, data)


def text(value):
    return value.encode("cp1252") + b"\0"


# ---------- part changes ----------
def props(data):
    count = struct.unpack_from("<I", data, 4)[0]
    cut = len(data) - 24 * count
    return data[:cut], [data[cut + 24 * i:cut + 24 * (i + 1)] for i in range(count)]


def with_props(head, entries):
    return head[:4] + struct.pack("<I", len(entries)) + head[8:] + b"".join(entries)


def prop_id(q):
    return struct.unpack_from("<H", q, 8)[0]


def keyword(key):
    """Keywords / ADD, in the target's form IDs."""
    return struct.pack("<B3xB3xH2x", 4, 2, 31) + pack(key) + struct.pack("<II", 1, 0)


# the round's own list: what a character with the gun is handed to fire
ADDONS = (MUNITIONS, "munitions - advanced calibers.esp")
AMMO_LISTS = {
    (F4, 0x01F66A): (F4, 0x067383), (F4, 0x01F279): (F4, 0x067387), (F4, 0x01F278): (F4, 0x067385),
    (F4, 0x01F673): (F4, 0x06738A), ("dlcnukaworld.esm", 0x037897): ("dlcnukaworld.esm", 0x037896),
    (ADDONS[0], 0xFAF): (ADDONS[0], 0xF9B), (ADDONS[0], 0xFB1): (ADDONS[0], 0xFA0),
    (ADDONS[0], 0x717): (ADDONS[0], 0x71E), (ADDONS[0], 0x7A2): (ADDONS[0], 0x7A9),
    (ADDONS[0], 0x30): (ADDONS[0], 0x34), (ADDONS[0], 0x5): (ADDONS[0], 0x8),
    (ADDONS[1], 0xAE): (ADDONS[1], 0xB1), (ADDONS[1], 0x19): (ADDONS[1], 0x1B),
}


def set_ammo_list(gun, ammo):
    at = [i for i, (s, _) in enumerate(gun) if s == "LNAM"]
    data = ("LNAM", pack(AMMO_LISTS[ammo]))
    if at:
        gun[at[0]] = data
    else:
        before = max(i for i, (s, _) in enumerate(gun) if s in ("DNAM", "FNAM", "CRDT", "INAM"))
        gun.insert(before + 1, data)


def set_float(prop, value):
    return struct.pack("<B3xB3xH2xfff", 1, 0, prop, value, 0.0, 0.0)


FIVE = "Five-seveN"
AN = "AN-94"

GUNS = {
    "fn": dict(
        plugin="FN57.esp", weapon=0xF9B, full="FN Five-seveN", item=FIVE, ammo=AMMO_57, weight=1.7, value=100,
        speed=1.0, drop_slots=("ap_FN57_Damage", "ap_FN57_Materials"), receiver=0x0FAF, own_slot="ap_FN57_Sight",
        irons=(0x0FB1, 0x13A2A),
        gone=(0x26E8, 0x26E9, 0x26EA, 0x26EB, 0x26EC, 0x26ED,  # damage
              0xB8CC, 0xB8CD, 0xB8CE, 0xC808,  # colors
              0x0F9F, 0x0FA0,  # grips that are only numbers
              0x365C, 0x365D, 0x365E,  # laser settings
              0x0FA7, 0x0FA8, 0x0FA9, 0x0FAA, 0x0FAB, 0x0FAC, 0x0FAD, 0x0FAE),  # receivers
        names={
            0x0FAF: "Standard Receiver", 0x0F9D: "Standard Barrel", 0x0F9E: "Threaded Barrel",
            0x1775: "Standard Muzzle", 0x9A42: "Thread Protector", 0x9A43: "SFN-57 Suppressor",
            0x1A48F: "SFN-57 Suppressor (Covered)", 0x0FA1: "Standard Grip", 0x0FA4: "20-Round Magazine",
            0xB12C: "30-Round Magazine", 0x8A6F: "Standard Slide", 0x35DE: "None", 0xA1E3: "Foxtrot2 Flashlight",
            0xB11E: "DBAL Laser", 0x8A62: "X400 Laser Light", 0x1F41: "FLL-1 Laser Light", 0x3658: "Laser On",
            0x0FB1: "Iron Sights", 0x13A2A: "Glow Sights", 0xC06C: "407C Reflex Sight", 0xCFA4: "EFLX Reflex Sight",
            0xF5AB: "Sight C Reflex Sight", 0x12AF3: "Venom Reflex Sight", 0x8AE9: "FastFire Reflex Sight",
            0x10C79: "Romeo Zero Reflex Sight", 0x8AEB: "SRO Reflex Sight", 0x9A40: "Romeo2 Reflex Sight",
            0x9A41: "Romeo2 Reflex Sight (Shroud)",
        },
        receiver_add=(), receiver_desc="Fires one round per trigger pull.",
        builds=(
            ("Service pistol", (0x0F9D, 0x0FA1, 0x0FA4, 0x0FAF, 0x0FB1, 0x35DE, 0x8A6F)),
            ("Light", (0x0F9D, 0x0FA1, 0x0FA4, 0x0FAF, 0x0FB1, 0x8A62, 0x3658, 0x8A6F)),
            ("Reflex", (0x0F9D, 0x0FA1, 0x0FA4, 0x0FAF, 0x8AEB, 0x35DE, 0x8A6F)),
            ("Suppressed", (0x0F9E, 0x1A48F, 0x0FA1, 0xB12C, 0x0FAF, 0x9A40, 0x35DE, 0x8A6F)),
        ),
    ),
    "an": dict(
        plugin="MWAN94.esp", weapon=0x6304, full="Izhmash AN-94", item=AN, ammo=AMMO_545, weight=5.0, value=100,
        speed=1.25, receiver=0x636A, irons=(0x630F,), own_slot="ap_Anovember94_Scope",
        drop_slots=("ap_Anovember94_Materials", "ap_Anovember94_Prestige", "PerksSpeed", "PerksHandling",
                    "PerksResistance"),
        gone_by_point=("ap_Anovember94_Materials", "ap_Anovember94_Prestige", "PerksSpeed", "PerksHandling",
                       "PerksResistance", "ap_Anovember94_Blueprints"),
        gone=(0x63B6, 0x63B7, 0x63B8,  # grip tapes
              0x63EA, 0x63EB, 0x63EC, 0x63ED, 0x63EE, 0x63EF),  # receivers
        names={
            0x636A: "Standard Receiver", 0x630D: "Standard Barrel", 0x640E: "330mm Barrel", 0x640F: "438mm Barrel",
            0x6410: "Sila Barrel", 0x630E: "Standard Stock", 0x6419: "Folded Stock", 0x641A: "Close Quarters Stock",
            0x641B: "Skeleton Stock", 0x641C: "Ultralight Stock", 0x641D: "Heavy Stock", 0x63B1: "Standard Grip",
            0x6310: "30-Round Magazine", 0x6427: "45-Round Magazine", 0x6428: "60-Round Casket Magazine",
            0x6366: "No Foregrip", 0x6431: "Tactical Foregrip", 0x6432: "Commando Foregrip",
            0x6363: "Standard Muzzle", 0x636C: "Lightweight Suppressor", 0x6370: "Monolithic Suppressor",
            0x63C1: "Tactical Suppressor", 0x63C2: "Compensator", 0x63C3: "Flash Guard", 0x63C4: "Muzzle Brake",
            0x630F: "Iron Sights", 0x642D: "3x Scope", 0x6436: "C480 3.5x Scope",
            0x6439: "Combat Holographic Sight", 0x643C: "Scout 3.25x Scope", 0x6447: "Calico Reflex Sight",
            0x6448: "West-Tek Mini Reflex Sight", 0x6449: "Operator Reflex Sight", 0x644A: "Viper Reflex Sight",
            0x644B: "Holo 7 Holographic Sight", 0x644C: "Monocle Reflex Sight", 0x644D: "LP945 Mini Reflex Sight",
            0x8A6C: "G.I. Mini Reflex Sight",
        },
        receiver_add=(AUTOMATIC_SOUND, SELECT_AUTO, SELECT_BURST, BURST_2),
        receiver_desc="Switches between semi, 2 round burst and full auto.",
        builds=(
            ("Service rifle", (0x630D, 0x6363, 0x630E, 0x63B1, 0x6310, 0x636A, 0x630F, 0x6366)),
            ("Marksman", (0x640F, 0x63C4, 0x630E, 0x63B1, 0x6310, 0x636A, 0x642D, 0x6366)),
            ("Assault", (0x630D, 0x63C2, 0x6419, 0x63B1, 0x6427, 0x636A, 0x6439, 0x6431)),
            ("Night raider", (0x640E, 0x636C, 0x641A, 0x63B1, 0x6310, 0x636A, 0x6448, 0x6432)),
        ),
    ),
}

found = {}
for folder, _, names in os.walk(args.mods):
    for name in names:
        if name.lower().endswith(".esp"):
            assert name.lower() not in found, f"two {name} under {args.mods}"
            found[name.lower()] = os.path.join(folder, name)


def mod_file(name):
    return File(found[name.lower()])


files = {
    "fn": mod_file("FN57.esp"),
    "fn-tr": mod_file("FN57_TR.esp"),
    "an": mod_file("MWAN94.esp"),
    "fo4": File(os.path.join(args.data, "Fallout4.esm")),
    "prp": File(os.path.join(args.live, "prp.esp")),
    "fixes": File(os.path.join(args.live, "Community Fixes Merged.esp")),
}
if files["fo4"].p.localized:
    assert esp.load_strings(files["fo4"].p, args.data), "no Fallout4 strings"
for m in more.MODS:
    files[m["plugin"]] = mod_file(m["plugin"])
    if m.get("tr"):
        files[m["tr"]] = mod_file(m["tr"])
files["grenades"] = mod_file(more.GRENADES)
print("built from:", *(f"{f.p.display} {f.md5}" for f in files.values()), sep="\n  ")

out = {s: [] for s in ("MISC", "WEAP", "QUST", "CONT", "COBJ", "OMOD", "FLST")}

for tag, g in GUNS.items():
    mod = files[tag]
    owner = g["plugin"].lower()
    editor = {}
    for sig in ("KYWD",):
        for key, _, s in mod.all(sig):
            editor[key] = dict(s)["EDID"].rstrip(b"\0").decode()
    parts = {key: s for key, _, s in mod.all("OMOD") if key[0] == owner}
    point = {key: editor.get(mod.p.key(struct.unpack_from("<I", dict(s)["DATA"], 16)[0])) for key, s in parts.items()}
    gone = {(owner, i) for i in g["gone"]} | {k for k, p in point.items() if p in g.get("gone_by_point", ())}
    named = {(owner, i): n for i, n in g["names"].items()}
    assert not set(named) & (gone - {(owner, g["receiver"])}), "a retired part has a name"
    missing = set(parts) - gone - set(named)
    assert not missing, f"{tag}: parts neither named nor retired: {sorted(hex(k[1]) for k in missing)}"
    assert set(named) | gone <= set(parts), "unknown part"

    loose = {}  # loose item -> name
    for key, s in parts.items():
        s = list(s)
        source = dict(s)
        head, entries = props(source["DATA"])
        kept_receiver = key == (owner, g["receiver"])
        if key in gone or kept_receiver:
            s = [(a, b) for a, b in s if a != "LNAM"]  # no loose item
        elif "LNAM" in source:
            loose[mod.p.key(struct.unpack("<I", source["LNAM"])[0])] = f"{g['item']} {named[key]}"
        if key in named:
            replace(s, "FULL", text(named[key]))
        if kept_receiver:
            replace(s, "DESC", text(g["receiver_desc"]))
            drop = {VALUE_PROP, WEIGHT_PROP, 79, 83, DAMAGE_PROP}
            entries = [q for q in entries if prop_id(q) not in drop]
        if key[1] in g["irons"]:
            entries = [q for q in entries if prop_id(q) != ZOOM_FOV]
        data = with_props(head, entries)
        if kept_receiver:
            count = struct.unpack_from("<I", data, 20)[0]
            slots = [data[24 + 4 * i:28 + 4 * i] for i in range(count)]
            kept = [x for x in slots if editor.get(mod.p.key(struct.unpack("<I", x)[0])) != g["own_slot"]]
            assert len(kept) == count - 1, "the receiver should carry the sight slot"
            data = data[:20] + struct.pack("<I", len(kept)) + b"".join(kept) + data[24 + 4 * count:]
        replace(s, "DATA", data)
        s = remap(mod, "OMOD", s)
        # added properties are already in the target's form IDs
        extra = []
        if kept_receiver:
            extra += [keyword(k) for k in g["receiver_add"]]
        if key[1] in g["irons"]:
            extra.append(set_float(ZOOM_FOV, 1.0))
        if extra:
            head, entries = props(dict(s)["DATA"])
            replace(s, "DATA", with_props(head, entries + extra))
        out["OMOD"].append(record("OMOD", key, s))

    for key, _, s in mod.all("MISC"):
        if key in loose:
            s = remap(mod, "MISC", s)
            replace(s, "FULL", text(loose.pop(key)))
            out["MISC"].append(record("MISC", key, s))
    assert not loose, loose

    # recipes: none for the gun, its ammo or retired parts. The others stay the author's: Free Crafting takes their
    # perks and materials away in the running game, and a part recipe stripped here may leave the bench shut.
    weapons = {key for key, _, _ in mod.all("WEAP")}
    ammo = {key for key, _, _ in mod.all("AMMO")}
    for key, _, s in mod.all("COBJ"):
        made = mod.p.key(struct.unpack("<I", dict(s).get("CNAM", bytes(4)))[0])
        if made in weapons or made in ammo or made in gone or made == (owner, g["receiver"]):
            keep = [(a, b) for a, b in s if a in ("EDID", "INTV")]
            keep.insert(1, ("CNAM", bytes(4)))
            out["COBJ"].append(record("COBJ", key, keep))
        else:
            assert made in named, made

    # the gun
    src = files["fn-tr"] if tag == "fn" else mod
    _, gun = src.record("WEAP", owner, g["weapon"])
    default = dict(gun)["OBTS"]
    gun = remap(src, "WEAP", [(a, b) for a, b in gun if a != "INRD"])  # parts never rename the gun
    replace(gun, "FULL", text(g["full"]))
    d = bytearray(dict(gun)["DNAM"])
    d[0:4] = pack(g["ammo"])
    struct.pack_into("<f", d, 4, g["speed"])
    struct.pack_into("<f", d, 59, g["weight"])
    struct.pack_into("<I", d, 63, g["value"])
    struct.pack_into("<H", d, 67, 0)  # damage comes from the ammo
    replace(gun, "DNAM", bytes(d))
    set_ammo_list(gun, g["ammo"])
    assert not any(a == "DAMA" for a, _ in gun)
    slots = dict(gun)["APPR"]
    drop = {new_id(k) for k, e in editor.items() if e in g["drop_slots"]}
    kept = [k for k in struct.unpack(f"<{len(slots) // 4}I", slots) if k not in drop]
    assert len(kept) == len(slots) // 4 - len(g["drop_slots"])
    # The sight slot sits on the gun itself. The game opens the weapon bench only for a gun with a recipe at one of
    # its own slots, and the receiver's has none.
    kept += [new_id(k) for k, e in editor.items() if e == g["own_slot"]]
    replace(gun, "APPR", struct.pack(f"<{len(kept)}I", *kept))
    if tag == "fn":
        words = list(struct.unpack(f"<{len(dict(gun)['KWDA']) // 4}I", dict(gun)["KWDA"])) + [new_id(SIDEARM)]
        replace(gun, "KWDA", struct.pack(f"<{len(words)}I", *words))
        replace(gun, "KSIZ", struct.pack("<I", len(words)))

    def build(ids, extra=()):
        block = struct.pack("<IIBBBBhBB", len(ids), 0, 0, 0, 0, 0, -1, 0, len(extra))
        block += b"".join(pack(k) for k in extra) + bytes(2)
        return block + b"".join(struct.pack("<IBBB", new_id((owner, i)), 0, 0, 1) for i in ids)

    combos = [("Default", build(g["builds"][0][1]))]
    for name, ids in g["builds"]:
        assert all((owner, i) in named for i in ids), name
        combos.append((name, build(ids, TEMPLATE_KEYWORDS)))
    start = next(i for i, (a, _) in enumerate(gun) if a == "OBTE")
    end = next(i for i, (a, _) in enumerate(gun) if a == "STOP")
    block = [("OBTE", struct.pack("<I", len(combos)))]
    for name, data in combos:
        block += [("OBTF", b""), ("FULL", text(name)), ("OBTS", data)]
    out["WEAP"].append(record("WEAP", (owner, g["weapon"]), gun[:start] + block + gun[end:]))

# ---------- the further guns (guns.py) ----------
meshes = {}  # the models made for light and laser casings
AMMO_PROPS = (17, 61)
COLORS = re.compile(r"\s*(?:- |\(|\[|, )?\b(FDE|Tan|Green|Red|RED|Black|Gray|Bronze|Plum|Banana|Brown)\b[\)\]]?\s*$")
BRACKET = re.compile(r"^\[([^\]]*)\]\s*")
CATEGORY = {"Mag": "Magazine", "Sights": "Sights", "Sight": "Sights"}
BARE = {"Standard", "Extended", "Threaded", "Default", "Long", "Short", "Medium"}


def plain(raw):
    """A part's name without its bracket, and the bracket."""
    m = BRACKET.match(raw)
    return (raw[m.end():].strip(), m.group(1)) if m else (raw.strip(), "")


def colors(names):
    """names: part -> name, of one slot. The color copies: of names that differ only in color, one stays."""
    groups = {}
    for key, name in names.items():
        m = COLORS.search(name)
        base = name[:m.start()].strip() if m else name.strip()
        if base:
            groups.setdefault(base, []).append((key, m.group(1) if m else None))
    gone = set()
    for members in groups.values():
        if len(members) > 1:
            keep = min(members, key=lambda x: (x[1] is not None, x[1] not in ("Black", "Red"), x[0]))
            gone |= {key for key, _ in members if key != keep[0]}
    return gone


def zstr(data):
    return data.rstrip(b"\0").decode("cp1252")


def set_capacity(entries, rounds):
    hit = [i for i, q in enumerate(entries) if prop_id(q) == 12]
    assert len(hit) == 1, "no single capacity"
    q = entries[hit[0]]
    entries[hit[0]] = q[:12] + struct.pack("<I", rounds) + q[16:]


keyword_names = {}
for name, f in list(files.items()):
    for key, _, s in f.all("KYWD"):
        keyword_names[key] = zstr(dict(s).get("EDID", b"\0"))


def slot_of(key):
    return (key[0] != F4 and keyword_names.get(key)) or f"{key[0]}:{key[1]:06X}"


def own_key(spec, owner):
    """The sight (or other) slot that moves from the receiver to the gun."""
    if isinstance(spec, tuple):
        return spec
    return next(k for k, e in keyword_names.items() if e == spec and k[0] == owner)


tactical = File(os.path.join(args.live, "TacticalReload.esm"))
reload_keywords = {key for key, _, _ in tactical.all("KYWD")}
report = []
listed = []  # guns added to the moddable weapons list
for m in more.MODS:
    mod = files[m["plugin"]]
    owner = m["plugin"].lower()
    parts = {key: s for key, _, s in mod.all("OMOD") if key[0] == owner}
    weapons = {key: s for key, _, s in mod.all("WEAP")}
    ap, raw, bracket = {}, {}, {}
    for key, s in parts.items():
        d = dict(s)
        ap[key] = slot_of(mod.p.key(struct.unpack_from("<I", d["DATA"], 16)[0]))
        raw[key], bracket[key] = plain(zstr(d.get("FULL", b"\0")))

    gone = {(owner, i) for i in m.get("gone", ())}
    for slot, kept in m.get("only", {}).items():
        inside = [k for k in parts if ap[k] == slot]
        assert inside and {(owner, i) for i in kept} <= set(inside), f"{owner}: slot {slot}"
        gone |= {k for k in inside if k[1] not in kept}

    def prefix(key):
        editor = zstr(dict(parts[key])["EDID"])
        return next(v for k, v in m.get("items", {}).items() if k in editor) if "items" in m else None

    for slot in set(ap.values()):
        for tag in {prefix(k) for k in parts if ap[k] == slot}:
            gone |= colors({k: raw[k] for k in parts if ap[k] == slot and prefix(k) == tag and k not in gone})

    names = {}
    for key in parts:
        if key in gone:
            continue
        name = m.get("names", {}).get(key[1])
        if name is None:
            name = m.get("rename", {}).get(raw[key], raw[key])
            if name in BARE and bracket[key]:
                category = bracket[key].split()[-1]
                name = f"{name} {CATEGORY.get(category, category)}"
        names[key] = name
    for slot in set(ap.values()):
        for tag in {prefix(k) for k in names if ap[k] == slot}:
            inside = [names[k] for k in names if ap[k] == slot and prefix(k) == tag and names[k]]
            double = {x for x in inside if inside.count(x) > 1}
            assert not double, f"{owner} {slot}: two parts named {double}"

    kept_in = {slot: [k for k in names if ap[k] == slot] for slot in set(ap.values())}
    # except in the base game's muzzle slot, where bare and the base game's own muzzles are the other choices
    fixed = {keys[0] for slot, keys in kept_in.items() if len(keys) == 1 and slot != f"{F4}:02249C"}
    receiver_slot = f"{F4}:024004"
    receivers = {k for k in names if ap[k] == receiver_slot}
    fixed |= receivers
    choosable = set(names) - fixed
    own = {own_key(g["own_slot"], owner) for g in m["guns"]}
    assert len(own) == 1
    own = own.pop()
    for g in m["guns"]:
        assert any(ap[k] == slot_of(own) or (own[0] == F4 and ap[k] == f"{F4}:{own[1]:06X}") for k in choosable), \
            f"{owner}: nothing to choose in the slot that keeps the bench open"

    loose = {}
    for key, s in parts.items():
        s = list(s)
        source = dict(s)
        head, entries = props(source["DATA"])
        receiver = key in receivers and key not in gone
        if key in gone or key in fixed:
            s = [(a, b) for a, b in s if a != "LNAM"]
        elif "LNAM" in source:
            item = prefix(key) or m["guns"][0]["item"]
            loose[mod.p.key(struct.unpack("<I", source["LNAM"])[0])] = f"{item} {names[key]}"
        if key in names and names[key]:
            replace(s, "FULL", text(names[key]))
        if key in receivers:
            desc = next((g["desc"] for g in m["guns"] if "desc" in g), None)
            if "DESC" in dict(s):
                replace(s, "DESC", text(desc or "Standard receiver."))
            entries = [q for q in entries if prop_id(q) not in (VALUE_PROP, WEIGHT_PROP, 79, 83, DAMAGE_PROP)]
        if key[1] not in m.get("unique_parts", ()):
            entries = [q for q in entries if prop_id(q) not in AMMO_PROPS]
        if key[1] in m.get("capacity", {}):
            set_capacity(entries, m["capacity"][key[1]])
        if key[1] in m.get("irons", ()):
            entries = [q for q in entries if prop_id(q) != ZOOM_FOV]
        given = struct.unpack_from("<I", source["DATA"], 20)[0]
        given = {slot_of(mod.p.key(struct.unpack_from("<I", source["DATA"], 24 + 4 * i)[0])) for i in range(given)}
        # a casing gets what its "On" parts hold: their light or laser in its model, and their changes to the gun
        brought = tuple(i for slot, i in m.get("include", {}).items() if slot in given)
        if brought:
            on = [dict(parts[owner, i]) for i in brought]
            for part in on:
                entries += props(part["DATA"])[1]
            was = zstr(source["MODL"])
            now = "IronManNewGuns\\" + was.removeprefix("Weapons\\")
            made = casings.combine(casings.asset(mod.path, was), [casings.asset(mod.path, zstr(p["MODL"])) for p in on])
            assert meshes.setdefault(now.lower(), (now, made))[1] == made, f"{now}: two different models"
            replace(s, "MODL", text(now))
        data = with_props(head, entries)
        if key in receivers:
            count = struct.unpack_from("<I", data, 20)[0]
            slots = [data[24 + 4 * i:28 + 4 * i] for i in range(count)]
            kept = [x for x in slots if mod.p.key(struct.unpack("<I", x)[0]) != own]
            if key in choosable or key in fixed:
                assert key in gone or len(kept) == count - 1, f"{owner} {key[1]:X}: the receiver should carry the slot"
            data = data[:20] + struct.pack("<I", len(kept)) + b"".join(kept) + data[24 + 4 * count:]
        replace(s, "DATA", data)
        s = remap(mod, "OMOD", s)
        extra = []
        if receiver:
            for g in m["guns"]:
                if "auto" in g.get("fire", ()):
                    extra += [keyword(AUTOMATIC_SOUND), keyword(SELECT_AUTO)]
                    break
        if key[1] in m.get("irons", ()):
            extra.append(set_float(ZOOM_FOV, 1.0))
        if extra:
            head, entries = props(dict(s)["DATA"])
            replace(s, "DATA", with_props(head, entries + extra))
        out["OMOD"].append(record("OMOD", key, s))

    for key, _, s in mod.all("MISC"):
        if key in loose:
            s = remap(mod, "MISC", s)
            replace(s, "FULL", text(loose.pop(key)))
            out["MISC"].append(record("MISC", key, s))
    assert not loose, f"{owner}: {loose}"

    # recipes stay only for parts there is a choice of
    for key, _, s in mod.all("COBJ"):
        made = mod.p.key(struct.unpack("<I", dict(s).get("CNAM", bytes(4)))[0])
        if made not in choosable:
            keep = [(a, b) for a, b in s if a in ("EDID", "INTV")]
            keep.insert(1, ("CNAM", bytes(4)))
            out["COBJ"].append(record("COBJ", key, keep))

    for g in m["guns"]:
        form = (owner, g["weapon"])
        src = files[m["tr"]] if m.get("tr") else mod
        _, gun = src.record("WEAP", owner, g["weapon"])
        drop_subs = {"INRD"} | ({"VMAD"} if m.get("no_scripts") else set())
        gun = remap(src, "WEAP", [(a, b) for a, b in gun if a not in drop_subs])
        replace(gun, "FULL", text(g["full"]))
        d = bytearray(dict(gun)["DNAM"])
        d[0:4] = pack(g["ammo"])
        if "weight" in g:
            struct.pack_into("<f", d, 59, g["weight"])
        struct.pack_into("<I", d, 63, g.get("value", 100))
        struct.pack_into("<H", d, 67, 0)
        replace(gun, "DNAM", bytes(d))
        set_ammo_list(gun, g["ammo"])
        assert not any(a == "DAMA" for a, _ in gun)
        slots = dict(gun)["APPR"]
        empty = {new_id(k) for k, e in keyword_names.items() if k[0] == owner and e in m.get("only", {})
                 and not m["only"][e]}
        kept = [k for k in struct.unpack(f"<{len(slots) // 4}I", slots) if k not in empty]
        assert new_id(own) not in kept
        kept.append(new_id(own))
        replace(gun, "APPR", struct.pack(f"<{len(kept)}I", *kept))
        # a reload patch may name a keyword that the installed Tactical Reload does not have
        missing = {new_id(k) for k in (src.p.key(i) for i in struct.unpack(
            f"<{len(dict(src.record('WEAP', owner, g['weapon'])[1])['KWDA']) // 4}I",
            dict(src.record('WEAP', owner, g['weapon'])[1])["KWDA"])) if k[0] == "tacticalreload.esm"
            and k not in reload_keywords}
        words = struct.unpack(f"<{len(dict(gun)['KWDA']) // 4}I", dict(gun)["KWDA"])
        if missing & set(words):
            words = [k for k in words if k not in missing]
            replace(gun, "KWDA", struct.pack(f"<{len(words)}I", *words))
            replace(gun, "KSIZ", struct.pack("<I", len(words)))
            report.append(f"{g['item']}: left out reload keywords that are not there: {[hex(k & 0xFFFFFF) for k in missing]}")
        # ordinary guns: no full-screen "you got something special" view when one is picked up, and they can be scrapped
        words = list(struct.unpack(f"<{len(dict(gun)['KWDA']) // 4}I", dict(gun)["KWDA"]))
        words = [k for k in words if k not in (new_id(FEATURED), new_id(UNSCRAPPABLE))]
        replace(gun, "KWDA", struct.pack(f"<{len(words)}I", *words))
        replace(gun, "KSIZ", struct.pack("<I", len(words)))
        if g.get("sidearm"):
            words = list(struct.unpack(f"<{len(dict(gun)['KWDA']) // 4}I", dict(gun)["KWDA"])) + [new_id(SIDEARM)]
            replace(gun, "KWDA", struct.pack(f"<{len(words)}I", *words))
            replace(gun, "KSIZ", struct.pack("<I", len(words)))

        def build(ids, extra=()):
            keys = [i if isinstance(i, tuple) else (owner, i) for i in ids]
            block = struct.pack("<IIBBBBhBB", len(keys), 0, 0, 0, 0, 0, -1, 0, len(extra))
            block += b"".join(pack(k) for k in extra) + bytes(2)
            return block + b"".join(struct.pack("<IBBB", new_id(k), 0, 0, 1) for k in keys)

        combos = [("Default", build(g["builds"][0][1]))]
        for name, ids in g["builds"]:
            bad = [hex(i) for i in ids if not isinstance(i, tuple) and (owner, i) not in names]
            assert not bad, f"{g['item']} {name}: unknown or retired {bad}"
            slots_used = [ap[(owner, i)] for i in ids if not isinstance(i, tuple)]
            twice = {x for x in slots_used if slots_used.count(x) > 1}
            assert not twice, f"{g['item']} {name}: two parts in {twice}"
            combos.append((name, build(ids, TEMPLATE_KEYWORDS)))
        start = next(i for i, (a, _) in enumerate(gun) if a == "OBTE")
        end = next(i for i, (a, _) in enumerate(gun) if a == "STOP")
        block = [("OBTE", struct.pack("<I", len(combos)))]
        for name, data in combos:
            block += [("OBTF", b""), ("FULL", text(name)), ("OBTS", data)]
        out["WEAP"].append(record("WEAP", form, gun[:start] + block + gun[end:]))
    report.append(f"{m['plugin']}: {len(choosable)} parts to choose, {len(fixed)} fixed, {len(gone)} retired: "
                  + ", ".join(sorted(f"{k[1]:X} {raw[k]}" for k in gone)))

    if m["plugin"] in more.NO_INJECTION:
        for key, _, s in mod.all("QUST"):
            s = [(a, b) for a, b in s if a != "VMAD"]
            d = dict(s)["DNAM"]
            replace(s, "DNAM", bytes([d[0] & ~0x11]) + d[1:])
            out["QUST"].append(record("QUST", key, remap(mod, "QUST", s)))
print(*report, sep="\n")

# grenades and mines: no recipes
for key, _, s in files["grenades"].all("COBJ"):
    keep = [(a, b) for a, b in s if a in ("EDID", "INTV")]
    keep.insert(1, ("CNAM", bytes(4)))
    out["COBJ"].append(record("COBJ", key, keep))

# Two mods each replace the moddable weapons list with their own copy, so the last would drop the other's gun.
_, s = files["fo4"].record("FLST", *more.MODDABLE_LIST)
base = remap(files["fo4"], "FLST", [(a, b) for a, b in s if a != "FULL"])
have = {b for a, b in base if a == "LNAM"}
for name in ("HK45.esp", "L118A2.esp"):
    _, s = files[name].record("FLST", *more.MODDABLE_LIST)
    for a, b in remap(files[name], "FLST", [(a, b) for a, b in s if a == "LNAM"]):
        if b not in have:
            have.add(b)
            base.append((a, b))
out["FLST"] = [record("FLST", more.MODDABLE_LIST, base)]

# ---------- no loot injection ----------
quests = list(files["fn"].all("QUST"))
assert len(quests) == 1
for key, _, s in quests:
    s = [(a, b) for a, b in s if a != "VMAD"]
    d = dict(s)["DNAM"]
    replace(s, "DNAM", bytes([d[0] & ~0x11]) + d[1:])  # not start-game enabled, not run once
    assert {a for a, _ in s} <= {"EDID", "FULL", "DNAM", "NEXT", "ANAM"}, [a for a, _ in s]
    out["QUST"].append(record("QUST", key, s))

# The author's trunks stand in four vanilla places. An empty container without a model is not there to see or open.
trunks = list(files["an"].all("CONT"))
assert len(trunks) == 5
for key, _, s in trunks:
    out["CONT"].append(record("CONT", key, [(a, b) for a, b in s if a in ("EDID", "OBND", "DATA")]))

# ---------- the author's stray vanilla edits, and FN57's change to the 10mm suppressor ----------
_, s = files["fo4"].record("MISC", F4, 0x59B02)
out["MISC"].append(record("MISC", (F4, 0x59B02), remap(files["fo4"], "MISC", s)))
_, s = files["fixes"].record("OMOD", F4, 0xD2A94)
if files["fixes"].p.localized:
    raise SystemExit("unexpected localized winner")
out["OMOD"].append(record("OMOD", (F4, 0xD2A94), remap(files["fixes"], "OMOD", s)))

# two objects in the USS Constitution that the author moved; the cell is PRP's
CELL = 0x3E805
flags, s = files["prp"].record("CELL", F4, CELL)
cell = record("CELL", (F4, CELL), remap(files["prp"], "CELL", s), flags)
refs = b""
for obj in (0xA3983, 0x1553AC):
    flags, s = files["fo4"].record("REFR", F4, obj)
    refs += record("REFR", (F4, obj), remap(files["fo4"], "REFR", s), flags)
children = group(new_id((F4, CELL)), 6, group(new_id((F4, CELL)), 9, refs))
cells = group(struct.unpack("<I", b"CELL")[0], 0,
              group(CELL % 10, 2, group(CELL // 10 % 10, 3, cell + children)))

# ---------- the file ----------
body, count = b"", 7  # the records and groups under CELL
for sig, records in out.items():
    body += group(struct.unpack("<I", sig.encode())[0], 0, b"".join(records))
    count += len(records) + 1
body += cells
head = sub("HEDR", struct.pack("<fII", 1.0, count, 0x800)) + sub("CNAM", b"Fallout Iron Man\0")
head += sub("SNAM", b"New gun mods by the list's rules. MWAN94.esp loads before prp.esp; this loads after both.\0")
for m in MASTERS:
    head += sub("MAST", m.encode("cp1252") + b"\0") + sub("DATA", bytes(8))
data = struct.pack("<4sIIIIHH", b"TES4", len(head), 0x200, 0, 0, 131, 0) + head + body
os.makedirs(args.out, exist_ok=True)
for name, made in meshes.values():
    mesh = os.path.join(args.out, "meshes", *name.split("\\"))
    os.makedirs(os.path.dirname(mesh), exist_ok=True)
    with open(mesh, "wb") as f:
        f.write(made)
print(len(meshes), "casing models")
path = os.path.join(args.out, "IronManNewGuns.esp")
with open(path, "wb") as f:
    f.write(data)
print(f"IronManNewGuns.esp: {len(data)} bytes, md5 {hashlib.md5(data).hexdigest()}, {len(MASTERS)} masters,",
      {k: len(v) for k, v in out.items()})
