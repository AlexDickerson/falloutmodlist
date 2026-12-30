"""Builds IronManThompsonDoI.esp: the Day of Infamy Thompson (Nexus 44830) by the list's rules, in place of
the base game's Thompson. The rules are those of tools/new-guns in the repository. The author's files are not changed.

    python -I build.py <M1928A1.esp> <Fallout4.esm> <IronManAttachmentNames.esp in play> <output folder>

The list's attachment naming (IronManAttachmentNames.esp) also overrides this gun's parts. Its names and descriptions
are carried over, and this plugin has to load after it, or it undoes the changes here.
"""
import hashlib
import os
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "missing-assets"))
import esp  # noqa: E402

SRC, FALLOUT, NAMED, OUT = sys.argv[1:5]
# The author's plugin has Fallout4.esm as its only master, so with these masters none of its form IDs move.
MASTERS = ["Fallout4.esm", "M1928A1.esp", "SelectFire.esp"]
OWN = 0x01000000
SELECT_AUTO = 0x02000802
TEMPLATE_KEYWORDS = (0xCF793, 0xCF797, 0xD9C98, 0x1642A6, 0x1642A7)  # as on the other guns' spawn builds
VALUE, DAMAGE, ZOOM_FOV = 29, 28, 49
GUN, VANILLA_GUN, VANILLA_LIST = 0xF99, 0x15B043, 0x188A7B

M1928, M1921, M1919 = 0x0F9B, 0x54816, 0x54815
RETIRED = {M1919, M1921, 0x3F01, 0x3F02, 0x3F03, 0x3F04, 0x3F05, 0x3F06, 0x3F07,  # receivers, ammo parts
           0x4E38, 0x4E3F, 0x4E40, 0x4E41, 0x4E42}  # condition parts
IRONS = {0x250CF, 0x250D4, 0x250D5, 0x250D6, 0x250DC}
SIGHT_SLOT, INTERNALS_SLOT, AMMO_SLOT = OWN | 0x1C81F, OWN | 0x4E3E, OWN | 0x3F08
NAMES = {
    0x0F9B: "Standard Receiver", 0x54815: "M1919 Receiver", 0x54816: "M1921 Receiver",
    0x0FAA: "Standard Barrel", 0x1C813: "Short Barrel", 0x1C81B: "Long Barrel", 0x1C81C: "Smooth Barrel",
    0x20C70: "Long Plain Barrel", 0x20C71: "Plain Barrel", 0x20C72: "Jacketed Barrel",
    0x0FAC: "Horizontal Foregrip", 0x0FAD: "Vertical Grip", 0x18D8: "Vertical Grip",
    0x0FA0: "20-Round Magazine", 0x0FA1: "30-Round Magazine", 0x0FAE: "50-Round Drum Magazine",
    0x5600: "No Muzzle", 0x1752: "Cutts Compensator", 0x281C: "Suppressor",
    0x250CF: "Iron Sights", 0x250D4: "Iron Sights (Raised)", 0x250D5: "M1A1 Sights", 0x250D6: "Simple Sights",
    0x250DC: "No Sights",
    0x0FAB: "Standard Stock", 0x250C9: "M1A1 Stock", 0x250CA: "M1A1 Pouched Stock", 0x250CB: "Lightweight Stock",
    0x55E2: "No Stock", 0x7280: "No Stock",
}
# receiver, barrel, foregrip, magazine, muzzle, sights, stock
BUILDS = (
    ("Service", (M1928, 0x0FAA, 0x0FAC, 0x0FA1, 0x1752, 0x250CF, 0x0FAB)),
    ("Drum", (M1928, 0x0FAA, 0x0FAD, 0x0FAE, 0x1752, 0x250CF, 0x0FAB)),
    ("Wartime", (M1928, 0x20C71, 0x0FAC, 0x0FA1, 0x5600, 0x250D5, 0x250C9)),
    ("Cut down", (M1928, 0x1C813, 0x18D8, 0x0FA0, 0x5600, 0x250CF, 0x55E2)),
)


def read(path, wanted):
    """(sig, object id, flags, version control, subrecords) of a plugin's records."""
    p = esp.Plugin(path, os.path.basename(path))
    for sig, form, flags, at, size in p.records(wanted):
        yield sig, form & 0xFFFFFF, form, flags, list(esp.subs(p.data(flags, at, size)))


def sub(sig, data):
    return sig.encode("latin1") + struct.pack("<H", len(data)) + data


def record(sig, form, flags, subs):
    body = b"".join(sub(s, d) for s, d in subs)
    return struct.pack("<4sIIIIHH", sig.encode(), len(body), flags & ~0x40000, form, 0, 131, 0) + body


def text(value):
    return value.encode("cp1252") + b"\0"


def u32(*values):
    return struct.pack(f"<{len(values)}I", *values)


def words(data):
    return list(struct.unpack(f"<{len(data) // 4}I", data))


def put(subs, sig, data):
    i = next(i for i, (s, _) in enumerate(subs) if s == sig)
    subs[i] = (sig, data)


def parts(data):
    """An OMOD's DATA as (head, properties)."""
    count = struct.unpack_from("<I", data, 4)[0]
    cut = len(data) - 24 * count
    return data[:cut], [data[cut + 24 * i:cut + 24 * (i + 1)] for i in range(count)]


def join(head, entries):
    return head[:4] + u32(len(entries)) + head[8:] + b"".join(entries)


def prop(entry):
    return struct.unpack_from("<H", entry, 8)[0]


def without_slots(data, gone):
    count = struct.unpack_from("<I", data, 20)[0]
    slots = words(data[24:24 + 4 * count])
    assert set(gone) <= set(slots), [hex(x) for x in slots]
    kept = [x for x in slots if x not in gone]
    return data[:20] + u32(len(kept), *kept) + data[24 + 4 * count:]


out = {s: [] for s in ("MISC", "WEAP", "QUST", "LVLI", "COBJ", "OMOD")}
source = list(read(SRC, ("MISC", "WEAP", "QUST", "COBJ", "OMOD")))
omods = {i: dict(s) for sig, i, _, _, s in source if sig == "OMOD"}
assert RETIRED | set(NAMES) <= set(omods)

# the names and descriptions in play; they are ASCII, so they carry over as bytes
listed = {}
p = esp.Plugin(NAMED, "IronManAttachmentNames.esp")
for sig, form, flags, at, size in p.records(("OMOD", "MISC")):
    owner, i = p.key(form)
    if owner == "m1928a1.esp":
        listed[sig, i] = {a: b for a, b in esp.subs(p.data(flags, at, size)) if a in ("FULL", "DESC")}


def carry(sig, i, subs):
    for a, b in listed.get((sig, i), {}).items():
        if any(x == a for x, _ in subs):
            put(subs, a, b)


loose = {}  # loose item's object id -> the part's name
for sig, i, form, flags, s in source:
    if sig != "OMOD":
        continue
    if i not in NAMES:  # part collections and the retired parts that no name is kept for
        assert i in RETIRED or dict(s)["EDID"].startswith(b"modcol_"), hex(i)
    keep_loose = i in NAMES and i not in RETIRED and i != M1928
    if "LNAM" in dict(s):
        if keep_loose:
            loose[struct.unpack("<I", dict(s)["LNAM"])[0] & 0xFFFFFF] = NAMES[i]
        else:
            s = [(a, b) for a, b in s if a != "LNAM"]
    if i in NAMES:
        put(s, "FULL", text(NAMES[i]))
    carry("OMOD", i, s)
    head, entries = parts(dict(s)["DATA"])
    if i in (M1928, M1921, M1919):
        entries = [q for q in entries if prop(q) not in (VALUE, DAMAGE)]
        if i != M1919:  # the gangster's unique has the M1921
            entries.append(struct.pack("<B3xB3xH2x", 4, 2, 31) + u32(SELECT_AUTO) + struct.pack("<II", 1, 0))
        data = without_slots(join(head, entries), (SIGHT_SLOT, INTERNALS_SLOT))
    else:
        if i in IRONS:
            entries = [q for q in entries if prop(q) != ZOOM_FOV]
            entries.append(struct.pack("<B3xB3xH2xfff", 1, 0, ZOOM_FOV, 1.0, 0.0, 0.0))
        data = join(head, entries)
    put(s, "DATA", data)
    if i in NAMES or "LNAM" in omods[i]:
        out["OMOD"].append(record(sig, form, flags, s))

for sig, i, form, flags, s in source:
    if sig == "MISC" and i in loose:
        put(s, "FULL", text("Thompson " + loose.pop(i)))
        carry("MISC", i, s)
        out["MISC"].append(record(sig, form, flags, s))
    elif sig == "COBJ":
        made = struct.unpack("<I", dict(s).get("CNAM", bytes(4)))[0]
        if made >> 24 == 1 and made & 0xFFFFFF in RETIRED | {M1928, GUN}:
            keep = [(a, b) for a, b in s if a in ("EDID", "INTV")]
            keep.insert(1, ("CNAM", bytes(4)))
            out["COBJ"].append(record(sig, form, flags, keep))
    elif sig == "QUST" and dict(s)["EDID"] == b"M1928A1_LLinject\0":  # loot comes from the loadouts
        s = [(a, b) for a, b in s if a != "VMAD"]
        d = dict(s)["DNAM"]
        put(s, "DNAM", bytes([d[0] & ~0x11]) + d[1:])
        out["QUST"].append(record(sig, form, flags, s))
    elif sig == "WEAP" and i == GUN:
        gun = [(a, b) for a, b in s if a != "INRD"]  # parts never rename the gun
        put(gun, "FULL", text("Colt M1928A1 Thompson"))
        d = bytearray(dict(gun)["DNAM"])
        assert len(d) == 132 and struct.unpack_from("<I", d)[0] == 0x01F66A
        struct.pack_into("<I", d, 63, 100)  # value, as the other guns
        struct.pack_into("<H", d, 67, 0)  # damage comes from the ammo
        put(gun, "DNAM", bytes(d))
        slots = words(dict(gun)["APPR"])
        assert AMMO_SLOT in slots and SIGHT_SLOT not in slots
        # The sight slot sits on the gun: the bench opens only for a gun with a recipe at one of its own slots.
        put(gun, "APPR", u32(*[x for x in slots if x != AMMO_SLOT], SIGHT_SLOT))

        def build(ids, extra=()):
            block = struct.pack("<IIBBBBhBB", len(ids), 0, 0, 0, 0, 0, -1, 0, len(extra)) + u32(*extra) + bytes(2)
            return block + b"".join(struct.pack("<IBBB", OWN | x, 0, 0, 1) for x in ids)

        combos = [("Default", build(BUILDS[0][1]))]
        combos += [(name, build(ids, TEMPLATE_KEYWORDS)) for name, ids in BUILDS]
        assert all(x in NAMES and x not in RETIRED for _, ids in BUILDS for x in ids)
        start = next(j for j, (a, _) in enumerate(gun) if a == "OBTE")
        end = next(j for j, (a, _) in enumerate(gun) if a == "STOP")
        block = [("OBTE", u32(len(combos)))]
        for name, data in combos:
            block += [("OBTF", b""), ("FULL", text(name)), ("OBTS", data)]
        out["WEAP"].append(record(sig, form, flags, gun[:start] + block + gun[end:]))
assert not loose, loose

# whatever still asks the game's own list for a Thompson gets this one
hits = 0
for sig, i, form, flags, s in read(FALLOUT, ("LVLI",)):
    if i != VANILLA_LIST:
        continue
    for j, (a, b) in enumerate(s):
        if a == "LVLO" and struct.unpack_from("<I", b, 4)[0] == VANILLA_GUN:
            s[j] = (a, b[:4] + u32(OWN | GUN) + b[8:])
            hits += 1
    out["LVLI"].append(record(sig, form, flags, s))
assert hits, "the base game's list does not hold its Thompson"

body, count = b"", 0
for sig, records in out.items():
    data = b"".join(records)
    body += struct.pack("<4sIIiIHH", b"GRUP", len(data) + 24, struct.unpack("<I", sig.encode())[0], 0, 0, 0, 0) + data
    count += len(records) + 1
head = sub("HEDR", struct.pack("<fII", 1.0, count, 0x800)) + sub("CNAM", b"Fallout Iron Man\0")
for m in MASTERS:
    head += sub("MAST", m.encode() + b"\0") + sub("DATA", bytes(8))
blob = struct.pack("<4sIIIIHH", b"TES4", len(head), 0x200, 0, 0, 131, 0) + head + body
os.makedirs(OUT, exist_ok=True)
path = os.path.join(OUT, "IronManThompsonDoI.esp")
with open(path, "wb") as f:
    f.write(blob)
print(len(blob), "bytes, md5", hashlib.md5(blob).hexdigest(), {k: len(v) for k, v in out.items()}, "list entries", hits)
