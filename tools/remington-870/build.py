"""Builds the three patch plugins that put Chrislor2882's Remington 870 (Nexus 71711) in place of the older 870s.

    python -I build.py --mod <folder with Remington870.esp> --live <live-plugin snapshot> --out <folder>

IronManRemington870.esp          damage on the ammo, one receiver, buckshot and slug only, no damage
                                 slot, camos or color copies, names, spawn builds, no injection quest
IronManRemington870Loadouts.esp  the lists of IronManLoadouts.esp that held an older 870, with this one
IronManRemington870Uniques.esp   unique guns moved to the new gun (their records keep their form IDs)

All three are light and add no records of their own. The author's files are not changed.
Build the second again after any change to IronManLoadouts.esp.
"""
import argparse
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp  # noqa: E402

ap = argparse.ArgumentParser()
for name in ("mod", "live", "out"):
    ap.add_argument("--" + name, required=True)
args = ap.parse_args()

SOURCE = "Remington870.esp"
F4 = 0x00000000
NEW = 0x02000000  # Remington870.esp as third master, which is also its own index in its file
GUN = NEW | 0x15
OLD_GUNS = {("cwhuntingshotgun.esp", 0xF12), ("huntingshotgun.esp", 0xF99), ("dakpoliceshotgun.esp", 0x3)}

RECEIVER_KEPT = 0x38
RECEIVERS_GONE = (0xB84, 0xB83, 0xBFA, 0xBFB, 0x3A, 0xBFC)
DAMAGE_PARTS = (0xBF2, 0xBF3, 0xBF4, 0xBF5, 0xBF6, 0xBF8)
AMMO_GONE = (0xBEF, 0xBF0)  # birdshot, dragon's breath
SLUG_PART = 0xBF1
CAMOS = (0xC17, 0xC18, 0xC19, 0xC1A, 0xC33)
RETICLES = (0xBA4, 0xBAA, 0xBAB)
COPIES = (0xC11, 0xC2F, 0xC30)  # Magpul stock in a second color, side saddles 2 and 3
RETIRED = set(RECEIVERS_GONE + DAMAGE_PARTS + AMMO_GONE + CAMOS + RETICLES + COPIES)

# Names in the scheme of tools/attachment-names.
NAMES = {
    0x38: "Standard Receiver", 0x36: "Standard Barrel", 0xB95: "Light Barrel", 0xB94: "Ported Barrel",
    0x37: "Police Stock", 0xBBD: "Wingmaster Stock", 0xBBE: "Marine Stock", 0xC10: "Colt Police Stock",
    0x8CD: "Muzzle Brake", 0xB99: "Cylinder Choke", 0xB98: "Full Choke", 0xB92: "Compensator", 0xB93: "Suppressor",
    0x39: "Iron Sights", 0xBD7: "Enhanced Iron Sights", 0xB9C: "Glow Sights", 0xBA0: "Calico Reflex Sight",
    0xB9E: "Holographic Sight", 0xBB1: "West-Tek Reflex Sight", 0xBA2: "OKP Reflex Sight",
    0xBDF: "Red Dot Sight", 0xC08: "ACOG Scope",
    0xB8A: "Laser (Right)", 0xBB9: "No Laser", 0xB8E: "Flashlight (Right)", 0xBB6: "Flashlight (Left)",
    0xBBA: "No Flashlight", 0xC2A: "Side Saddle", 0xC29: "No Side Saddle",
    0xBEE: "Buckshot Shells", 0xBF1: "Slug Shells",
}

WEIGHT, VALUE = 5.5, 65  # as the Police Shotgun it replaces


def sub(sig, data):
    return sig.encode("latin1") + struct.pack("<H", len(data)) + data


class File:
    def __init__(self, path):
        self.p = esp.Plugin(path, os.path.basename(path))
        self.md5 = hashlib.md5(open(path, "rb").read()).hexdigest()

    def records(self, *types):
        """(type, raw header, form ID as stored, subrecords)"""
        for sig, form, flags, at, size in self.p.records(types):
            yield sig, bytes(self.p.buf[at - 24:at]), form, list(esp.subs(self.p.data(flags, at, size)))

    def find(self, sig, object_id, owner):
        for rec in self.records(sig):
            if self.p.key(rec[2]) == (owner, object_id):
                return rec
        raise SystemExit(f"{self.p.display}: no {sig} {owner} {object_id:X}")


def record(header, subs):
    body = b"".join(sub(s, d) for s, d in subs)
    flags = struct.unpack_from("<I", header, 8)[0] & ~0x40000  # never compressed
    return header[:4] + struct.pack("<II", len(body), flags) + header[12:24] + body


def plugin(name, masters, groups, about):
    body, count = b"", 0
    for sig, records in groups:
        data = b"".join(records)
        body += struct.pack("<4sI4sIII", b"GRUP", len(data) + 24, sig.encode(), 0, 0, 0) + data
        count += len(records) + 1
    head = sub("HEDR", struct.pack("<fII", 1.0, count, 0x800)) + sub("CNAM", b"Fallout Iron Man\0")
    head += sub("SNAM", about.encode() + b"\0")
    for m in masters:
        head += sub("MAST", m.encode("cp1252") + b"\0") + sub("DATA", bytes(8))
    data = struct.pack("<4sIIIIHH", b"TES4", len(head), 0x200, 0, 0, 131, 0) + head + body
    assert len(masters) <= 253
    path = os.path.join(args.out, name)
    with open(path, "wb") as f:
        f.write(data)
    print(f"{name}: {os.path.getsize(path)} bytes, md5 {hashlib.md5(data).hexdigest()}, {len(masters)} masters")


def replace(subs, sig, data):
    i = next(i for i, (s, _) in enumerate(subs) if s == sig)
    subs[i] = (sig, data)


# ---------- the source mod ----------
mod = File(os.path.join(args.mod, SOURCE))
assert [m.lower() for m in mod.p.master_names] == ["fallout4.esm", "dlccoast.esm"], mod.p.master_names
live = {n: File(os.path.join(args.live, n)) for n in (
    "AttachmentBalance.esp", "CWShotgunRevolver.esp", "WeaponBalance.esp", "IronManLoadouts.esp")}
print("built from:", SOURCE, mod.md5, *(f"{n} {f.md5}" for n, f in live.items()), sep="\n  ")
os.makedirs(args.out, exist_ok=True)

# ---------- parts ----------
def props(data):
    count = struct.unpack_from("<I", data, 4)[0]
    cut = len(data) - 24 * count
    return data[:cut], [data[cut + 24 * i:cut + 24 * (i + 1)] for i in range(count)]


def with_props(head, entries):
    return head[:4] + struct.pack("<I", len(entries)) + head[8:] + b"".join(entries)


DAMAGE_PROPS = {28, 77}  # AttackDamage, DamageTypeValues
pid = lambda q: struct.unpack_from("<H", q, 8)[0]

# The slug part copies the Toz Mini Rhino's from AttachmentBalance, without its material swap.
slug_file = live["AttachmentBalance.esp"]
_, _, _, slug_subs = slug_file.find("OMOD", 0xF0E, "cwshotgunrevolver.esp")
slug_ammo_index = 3  # WeaponBalance.esp in our masters
slug_props = []
for q in props(dict(slug_subs)["DATA"])[1]:
    name = pid(q)
    if name == 89:  # MaterialSwaps
        continue
    if name == 61:  # Ammo
        value = struct.unpack_from("<I", q, 12)[0]
        assert slug_file.p.key(value) == ("weaponbalance.esp", 0x901), slug_file.p.key(value)
        q = q[:12] + struct.pack("<I", slug_ammo_index << 24 | 0x901) + q[16:]
    elif q[0] in (4, 6):  # any other form ID must be the base game's
        assert struct.unpack_from("<I", q, 12)[0] >> 24 == 0, name
    slug_props.append(q)

omods, miscs, renamed = [], [], {}
misc_records = {rec[2] & 0xFFFFFF: rec for rec in mod.records("MISC")}
for _, header, form, subs in mod.records("OMOD"):
    obj, changed = form & 0xFFFFFF, False
    data = dict(subs)["DATA"]
    head, entries = props(data)
    if obj == SLUG_PART:
        replace(subs, "DATA", with_props(head, slug_props))
        changed = True
    elif obj in RECEIVERS_GONE or obj in DAMAGE_PARTS or obj in AMMO_GONE:
        replace(subs, "DATA", with_props(head, [q for q in entries if pid(q) not in DAMAGE_PROPS]))
        changed = True
    if obj in NAMES:
        replace(subs, "FULL", NAMES[obj].encode("cp1252") + b"\0")
        loose = dict(subs).get("LNAM")
        if loose and struct.unpack("<I", loose)[0] >> 24 == 2:
            renamed[struct.unpack("<I", loose)[0] & 0xFFFFFF] = NAMES[obj]
        changed = True
    if changed:
        omods.append(record(header, subs))
for obj, name in sorted(renamed.items()):
    _, header, _, subs = misc_records[obj]
    replace(subs, "FULL", f"Remington 870 {name}".encode("cp1252") + b"\0")
    miscs.append(record(header, subs))

# ---------- recipes ----------
cobjs, retired_seen = [], set()
slug_recipe = None
for _, _, _, s in live["CWShotgunRevolver.esp"].records("COBJ"):
    d = dict(s)
    if struct.unpack("<I", d.get("CNAM", bytes(4)))[0] & 0xFFFFFF == 0xF0E:
        slug_recipe = d
assert slug_recipe, "no slug recipe in CWShotgunRevolver.esp"
for _, header, form, subs in mod.records("COBJ"):
    made = struct.unpack("<I", dict(subs).get("CNAM", bytes(4)))[0]
    if made >> 24 != 2:
        continue
    obj = made & 0xFFFFFF
    if obj in RETIRED:
        replace(subs, "CNAM", bytes(4))
        retired_seen.add(obj)
    elif obj == SLUG_PART:
        # parts and perk of the other slug recipe
        keep = [(s, d) for s, d in subs if s not in ("FVPA", "DESC", "CTDA")]
        at = next(i for i, (s, _) in enumerate(keep) if s == "CNAM")
        keep[at:at] = [(s, slug_recipe[s]) for s in ("FVPA", "DESC", "CTDA") if s in slug_recipe]
        subs = keep
    else:
        continue
    cobjs.append(record(header, subs))
assert retired_seen == RETIRED, sorted(RETIRED - retired_seen)

# ---------- the gun ----------
_, gun_header, _, gun = mod.find("WEAP", 0x15, SOURCE.lower())


def patched_gun(subs):
    subs = list(subs)
    at = next(i for i, (s, _) in enumerate(subs) if s == "FULL")
    subs[at] = ("FULL", b"Remington 870\0")
    d = bytearray(dict(subs)["DNAM"])
    struct.pack_into("<f", d, 59, WEIGHT)
    struct.pack_into("<I", d, 63, VALUE)
    struct.pack_into("<H", d, 67, 0)  # damage comes from the ammo
    replace(subs, "DNAM", bytes(d))
    # no damage modifier slot
    slots = dict(subs)["APPR"]
    kept = [k for k in struct.unpack(f"<{len(slots) // 4}I", slots)
            if not (k >> 24 == 2 and editor_id("KYWD", k) == "ap_DamageModifier")]
    assert len(kept) == len(slots) // 4 - 1
    replace(subs, "APPR", struct.pack(f"<{len(kept)}I", *kept))
    return subs


def editor_id(sig, form):
    for _, _, f, s in mod.records(sig):
        if f == form:
            return dict(s)["EDID"].rstrip(b"\0").decode()


def includes(block):
    count = struct.unpack_from("<I", block)[0]
    start = 16 + 4 * block[15] + 2
    return [struct.unpack_from("<I", block, start + 7 * i)[0] for i in range(count)]


default = next(d for s, d in gun if s == "OBTS")
# null muzzle, range offset: the base game parts of the default build
base = [f for f in includes(default) if f >> 24 == 0]
assert len(base) == 2, base
# the keywords IronManGunBuilds puts on its spawn builds (if_tmp_*)
TEMPLATE_KEYWORDS = (0xCF793, 0xCF797, 0xD9C98, 0x1642A6, 0x1642A7)
BARREL_STD, BARREL_LIGHT, BARREL_PORTED = 0x36, 0xB95, 0xB94
STOCK_POLICE, STOCK_WINGMASTER, STOCK_MARINE, STOCK_MAGPUL = 0x37, 0xBBD, 0xBBE, 0xC10
IRON, ENHANCED = 0x39, 0xBD7
NO_SADDLE, SADDLE = 0xC29, 0xC2A


def build(barrel, stock, sight, saddle):
    parts = [NEW | barrel, NEW | stock, NEW | sight, NEW | RECEIVER_KEPT, NEW | 0xBB9, NEW | 0xBBA, NEW | saddle] + base
    block = struct.pack("<IIBBBBhBB", len(parts), 0, 0, 0, 0, 0, -1, 0, len(TEMPLATE_KEYWORDS))
    block += struct.pack(f"<{len(TEMPLATE_KEYWORDS)}I", *TEMPLATE_KEYWORDS) + bytes(2)
    return block + b"".join(struct.pack("<IBBB", f, 0, 0, 1) for f in parts)


BUILDS = (
    ("Field gun", build(BARREL_STD, STOCK_WINGMASTER, IRON, NO_SADDLE)),
    ("Police gun", build(BARREL_STD, STOCK_POLICE, IRON, SADDLE)),
    ("Marine gun", build(BARREL_STD, STOCK_MARINE, IRON, NO_SADDLE)),
    ("Guard gun", build(BARREL_LIGHT, STOCK_MAGPUL, ENHANCED, SADDLE)),
)


def with_templates(subs, combos):
    start = next(i for i, (s, _) in enumerate(subs) if s == "OBTE")
    end = next(i for i, (s, _) in enumerate(subs) if s == "STOP")
    block = [("OBTE", struct.pack("<I", len(combos)))]
    for name, data in combos:
        block += [("OBTF", b""), ("FULL", name.encode() + b"\0"), ("OBTS", data)]
    return subs[:start] + block + subs[end:]


new_gun = patched_gun(gun)
weap = record(gun_header, with_templates(new_gun, (("Default", default),) + BUILDS))

# The author's quest adds the gun to lists at level 5. It no longer starts and has no script.
quests = []
for _, header, form, subs in mod.records("QUST"):
    subs = [(s, d) for s, d in subs if s != "VMAD"]
    d = dict(subs)["DNAM"]
    replace(subs, "DNAM", bytes([d[0] & ~0x11]) + d[1:])  # not start-game enabled, not run once
    quests.append(record(header, subs))
assert len(quests) == 1

plugin("IronManRemington870.esp", ["Fallout4.esm", "DLCCoast.esm", SOURCE, "WeaponBalance.esp"],
       [("MISC", miscs), ("WEAP", [weap]), ("QUST", quests), ("COBJ", cobjs), ("OMOD", omods)],
       "The Remington 870 of Nexus 71711 by our rules. Needs Remington870.esp; load after it and WeaponBalance.")

# ---------- lists ----------
lo = live["IronManLoadouts.esp"]
lo_masters = list(lo.p.master_names)
# Remington870.esp loads just before the first older 870, so it takes that place among the masters.
order = [n.lower() for n in esp.lines(os.path.join(args.live, "loadorder.txt"))]
first_old = min(order.index(g) for g, _ in OLD_GUNS)
at = next(i for i, m in enumerate(lo_masters) if order.index(m.lower()) >= first_old)
masters = lo_masters[:at] + [SOURCE] + lo_masters[at:] + ["IronManLoadouts.esp"]
assert [order.index(m.lower()) for m in lo_masters] == sorted(order.index(m.lower()) for m in lo_masters)


def moved(data, offset=0):
    """A form ID of IronManLoadouts.esp, restated for our master list."""
    form = struct.unpack_from("<I", data, offset)[0]
    if not form or form >> 24 < at:
        return data
    return data[:offset] + struct.pack("<I", form + (1 << 24)) + data[offset + 4:]


gun_in_lists = at << 24 | 0x15
lists = []
for _, header, form, subs in lo.records("LVLI"):
    hit = 0
    for i, (s, d) in enumerate(subs):
        if s == "LVLO" and lo.p.key(struct.unpack_from("<I", d, 4)[0]) in OLD_GUNS:
            subs[i] = (s, d[:4] + struct.pack("<I", gun_in_lists) + d[8:])
            hit += 1
        elif s == "LVLO":
            subs[i] = (s, moved(d, 4))
        elif s in ("LLKC", "LVLG", "LVSG"):
            assert s != "LLKC" or len(d) == 8, "more than one filter"
            subs[i] = (s, moved(d))
        else:
            assert s in ("EDID", "OBND", "LVLD", "LVLM", "LVLF", "LLCT"), s
    if hit:
        total = sum(1 for s, _ in subs if s == "LVLO")
        print(f"  list {dict(subs)['EDID'].rstrip(bytes(1)).decode()}: {hit} of {total} entries now the new gun")
        header = header[:12] + moved(header[12:16]) + header[16:]
        lists.append(record(header, subs))
plugin("IronManRemington870Loadouts.esp", masters, [("LVLI", lists)],
       "The new Remington 870 in place of the older three. Load after IronManLoadouts.")

# ---------- uniques ----------
# Only those whose look is made of parts move. The others wear a material swap made for their old model.
wb = live["WeaponBalance.esp"]
_, _, _, old = wb.find("WEAP", 0x36, "dakpoliceshotgun.esp")
old_first = dict(reversed(old))  # the first of each, so the gun's FULL and not a template's
unique = patched_gun(gun)
replace(unique, "EDID", old_first["EDID"])
at = next(i for i, (s, _) in enumerate(unique) if s == "FULL")
full = old_first["FULL"]
if wb.p.localized:
    raise SystemExit("WeaponBalance.esp is localized")
unique[at] = ("FULL", full)
unique = [(s, d) for s, d in unique if s != "INRD"]
d = bytearray(dict(unique)["DNAM"])
speed = struct.unpack_from("<f", d, 8)[0]
struct.pack_into("<f", d, 8, speed * 1.05)  # its fast receiver: 5 percent faster reload
struct.pack_into("<H", d, 52, 8)            # its 8-round tube
replace(unique, "DNAM", bytes(d))
parts = [NEW | BARREL_PORTED, NEW | STOCK_MAGPUL, NEW | IRON, NEW | RECEIVER_KEPT, NEW | 0xBB9, NEW | 0xBBA,
         NEW | NO_SADDLE] + base
block = struct.pack("<IIBBBBhBB", len(parts), 0, 0, 0, 0, 0, -1, 1, 0) + bytes(2)
block += b"".join(struct.pack("<IBBB", f, 0, 0, 1) for f in parts)
unique = with_templates(unique, (("Default", block),))
header = gun_header[:12] + struct.pack("<I", 3 << 24 | 0x36) + gun_header[16:]
plugin("IronManRemington870Uniques.esp", ["Fallout4.esm", "DLCCoast.esm", SOURCE, "DakPoliceShotgun.esp"],
       [("WEAP", [record(header, unique)])],
       "Unfinished Business on the new Remington 870. Load after every plugin that changes guns.")
