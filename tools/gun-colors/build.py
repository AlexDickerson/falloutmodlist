"""Builds "Iron Man - Gun Colors" (prototype): colors for the handguards, stocks, grips and magazines of the MWII M4.

    python -B build.py --mo2 <Mod Organizer folder> --profile <profile> --out <mod folder>

Nothing of any gun mod's textures is copied or changed. Each color is a set of materials that point at the same
textures and turn on the engine's greyscale-to-palette lookup: the diffuse's green channel picks a texel of our own
small table, one table per material. parts.json says for every option how its material is painted:

    full  one finish all over: the whole range takes the color, only bright lettering stays neutral
    cut   paint on darker hardware: what is brighter than the cut takes the color
    keep  a dark body with brighter pieces that must stay as they are (a magazine's follower or brass)

A material swap applies to the whole gun. The handguards that shared a material with the barrel at the same brightness
get their meshes repointed to a copy of it under a path of their own (IronManHandguards' meshes, so this mod has to
beat that one). parts.json leaves out what can't be told apart by brightness from a muzzle device's. There is one color slot for each kind of part, offered only by the
options that can be painted. Their records are read from the plugin that has the winning version and get only the
slot added. Needs IronManHandguards.esp. Player guns only: nothing puts a color on a spawned gun."""
import argparse
import glob
import json
import os
import struct
import sys
import zlib

import bgsm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, os.pardir, "handguard-cuts"))
from nifio import Nif                                             # noqa: E402
PLUGIN = "IronManGunColors.esp"
OWN_MOD = "Iron Man - Gun Colors"
GUN_MOD = "MWIIM4.esp"
M4_KEYWORD = 0x000002                     # MNAM of the M4's attachments
# key, name, paint color (sRGB); None is the factory finish. Ids follow the order: add at the end.
COLORS = [("factory", "Factory", None), ("black", "Black", (38, 38, 40)), ("olive", "Olive", (74, 77, 52)),
          ("grey", "Grey", (60, 63, 67)), ("tan", "Tan", (105, 92, 77))]
ROWS = 8                                  # each color takes two rows of the table, so filtering can't mix them
MOST_SHADE = 1.6                          # or the bright specks of a very dark texture come out washed out
# ids are saved in people's games: never change them, never reorder COLORS
SLOTS = {"handguard": dict(title="Handguard", keyword=0x800, swaps=0x810, colors=0x820, recipes=0x840),
         "stock": dict(title="Stock", keyword=0x801, swaps=0x850, colors=0x860, recipes=0x870),
         "grip": dict(title="Grip", keyword=0x802, swaps=0x880, colors=0x890, recipes=0x8A0),
         "magazine": dict(title="Magazine", keyword=0x803, swaps=0x8B0, colors=0x8C0, recipes=0x8D0)}


def lin(v):
    v /= 255
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def srgb(v):
    v = min(max(v, 0), 1)
    return round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055))


def ramp(x, low, high):
    return min(max((x - low) / (high - low), 0), 1)


def texel(g, rgb, how):
    """The table's color for this green of the diffuse. how: the material's entry in parts.json."""
    shade = min(lin(g) / lin(how["ref"]), MOST_SHADE)
    painted = [srgb(lin(c) * shade) for c in rgb]
    kept = (g, g, g)
    if how["mode"] == "full":
        low = max(60, 1.6 * how["ref"])
        keep = ramp(g, low, low + 10)
    elif how["mode"] == "cut":
        keep = 1 - ramp(g, how["low"], how["high"])
    else:                                 # the bright pieces keep their hue, lettering brighter still is neutral
        keep = ramp(g, how["low"], how["high"])
        fade = ramp(g, 90, 105)
        kept = [min(255, g * (t * (1 - fade) + fade)) for t in how["tint"]]
    return [round(keep * k + (1 - keep) * c) for k, c in zip(kept, painted)]


def table(how):
    """A 256 wide BGRA .dds: column = the diffuse's green, rows = colors."""
    painted = [c[2] for c in COLORS if c[2]]
    pixels = b""
    for row in range(ROWS):
        for g in range(256):
            out = texel(g, painted[row // 2], how)
            pixels += bytes((out[2], out[1], out[0], 255))
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0x100F, ROWS, 256, 1024, 0, 1)
    head += struct.pack("<2I4s5I", 32, 0x41, b"\0\0\0\0", 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    head += struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    return head + pixels


def slug(material):
    return material.lower().rsplit(".", 1)[0].replace("/", "_").replace(" ", "_")


def material(original, name, index):
    """The gun mod's material with the lookup on, for the color of this index among the painted ones."""
    m = bgsm.read(original)
    m["palette"] = True
    m["greyscale"] = z(f"IronMan/Recolor/{slug(name)}_lut.dds")
    m["palette_scale"] = (2 * index + 1) / ROWS
    return bgsm.write(m)


def repoint(data, renamed):
    """The mesh with these materials under their new paths. renamed: {old: new}, both as parts.json writes them."""
    nif = Nif(data)
    if nif.out() != data:
        raise SystemExit("the mesh doesn't read back as it was")
    left = dict(renamed)
    for i, value in enumerate(nif.str):
        path = value.decode("latin1").replace("\\", "/").lower()
        at = path.find("materials/")
        old = path[at + len("materials/"):] if at >= 0 else path
        if old in renamed:
            nif.str[i] = ("Materials\\" + renamed[old].replace("/", "\\")).encode("latin1")
            left.pop(old, None)
    if left:
        raise SystemExit(f"the mesh doesn't use {', '.join(left)}")
    return nif.out()


def write(out, path, data):
    target = os.path.join(out, *path.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as f:
        f.write(data)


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


def omod_data(attach_point, properties):
    """includes, properties, two flags, form type, rank, tier, attach point, slots, items, property list"""
    return u32(0, len(properties)) + b"\0\0WEAP\0\0" + u32(attach_point, 0, 0) + b"".join(properties)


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
    """The OMOD records of these (plugin, id) as this plugin has them. A form is (plugin, id) there, or 0."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 24 + struct.unpack_from("<I", data, 4)[0]
    masters = [v[:-1].decode("cp1252") for s, v in subrecords(data[24:pos]) if s == "MAST"]
    names = masters + [os.path.basename(path)]

    def form(x):
        return (names[min(x >> 24, len(masters))], x & 0xFFFFFF) if x else 0

    found = {}
    while pos < len(data):
        size = struct.unpack_from("<I", data, pos + 4)[0]
        if data[pos + 8:pos + 12] == b"OMOD":
            p = pos + 24
            while p < pos + size:
                length, flags, x = struct.unpack_from("<III", data, p + 4)
                key = form(x)
                if key and (key[0].lower(), key[1]) in wanted:
                    body = data[p + 24:p + 24 + length]
                    body = zlib.decompress(body[4:]) if flags & 0x40000 else body
                    found[(key[0].lower(), key[1])] = (key, list(subrecords(body)), form)
                p += 24 + length
        pos += size
    if missing := wanted - set(found):
        raise SystemExit(f"{path} has no record for {', '.join(f'{p} {i:06X}' for p, i in sorted(missing))}")
    return found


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


def plugin(parts, records, load_order):
    """parts: parts.json. records: {(plugin, id): (key, subrecords, form)} of its options."""
    # masters: whatever the records point into, the gun mod, and the plugins the records come from, in load order
    wanted = {GUN_MOD.lower()}
    for key, subs, form in records.values():
        def note(x, form=form):
            if f := form(x):
                wanted.add(f[0].lower())
            return 0
        wanted.add(key[0].lower())
        map_forms(subs, note, 0)
    wanted |= {o["record_in"].lower() for o in parts["options"]}
    masters = [p for p in load_order if p.lower() in wanted]
    if missing := wanted - {m.lower() for m in masters}:
        raise SystemExit(f"not in the load order: {', '.join(sorted(missing))}")
    lower = [m.lower() for m in masters]
    own = len(masters) << 24

    def final(f):
        return lower.index(f[0].lower()) << 24 | f[1] if f else 0

    gun = lower.index(GUN_MOD.lower()) << 24
    groups = {"KYWD": [], "MSWP": [], "OMOD": [], "COBJ": []}
    for o in parts["options"]:
        key, subs, form = records[(o["plugin"].lower(), int(o["id"], 16))]
        slot = own | SLOTS[o["type"]]["keyword"]
        groups["OMOD"].append(record("OMOD", final(key), map_forms(subs, lambda x: final(form(x)), slot)))
    for kind, slot in SLOTS.items():
        keyword, title = own | slot["keyword"], slot["title"]
        groups["KYWD"].append(record("KYWD", keyword, sub("EDID", z(f"ap_IM_{title}Color")) + sub("FULL", z(f"{title} Color"))
                                     + sub("TNAM", u32(2))))
        names = [n for n, how in parts["materials"].items() if how["type"] == kind]
        for n, (color, label, rgb) in enumerate(COLORS):
            made = own | (slot["colors"] + n)
            properties = []
            if rgb:
                swap = own | (slot["swaps"] + n)
                pairs = b"".join(sub("BNAM", z(m.replace("/", "\\"))) + sub("SNAM", z(f"IronMan\\Recolor\\{slug(m)}_{color}.bgsm"))
                                 for m in names)
                groups["MSWP"].append(record("MSWP", swap, sub("EDID", z(f"IM_swap_{title}_{color}")) + pairs))
                properties.append(add_material_swap(swap))
            groups["OMOD"].append(record("OMOD", made, sub("EDID", z(f"IM_{title}Color_{color}")) + sub("FULL", z(label))
                                         + sub("DATA", omod_data(keyword, properties)) + sub("MNAM", u32(gun | M4_KEYWORD))))
            groups["COBJ"].append(record("COBJ", own | (slot["recipes"] + n), sub("EDID", z(f"IM_co_{title}Color_{color}"))
                                         + sub("DESC", z("")) + sub("CNAM", u32(made)) + sub("INTV", struct.pack("<HH", 1, 0))))
    total = sum(map(len, groups.values()))
    head = sub("HEDR", struct.pack("<fiI", 1.0, total + len(groups), 0x900)) + sub("CNAM", z("Claude"))
    head += sub("SNAM", z("Colors for parts of the MWII M4 (prototype). Built by tools/gun-colors."))
    for m in masters:
        head += sub("MAST", z(m)) + sub("DATA", bytes(8))
    out = b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head
    return out + b"".join(group(sig, records_) for sig, records_ in groups.items())


def lines(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return [l.strip() for l in f if l.strip() and l[0] != "#"]


class Profile:
    """The files a Mod Organizer profile shows the game: loose files of its mods, then their general archives."""
    def __init__(self, mo2, profile):
        folder = os.path.join(mo2, "profiles", profile)
        self.mods = [os.path.join(mo2, "mods", l[1:]) for l in lines(os.path.join(folder, "modlist.txt"))
                     if l[0] == "+" and not l[1:].startswith(OWN_MOD) and not l.endswith("_separator")]
        self.load_order = ["Fallout4.esm"] + [l[1:] for l in lines(os.path.join(folder, "plugins.txt"))
                                              if l[0] == "*" and l[1:].lower() != "fallout4.esm"]
        self.archived = None

    def loose(self, path):
        for root in self.mods:
            found = os.path.join(root, *path.split("/"))
            if os.path.isfile(found):
                return found
        return None

    def read(self, path):
        if found := self.loose(path):
            with open(found, "rb") as f:
                return f.read()
        if self.archived is None:
            self.archived = {}
            for root in self.mods[::-1]:                      # the higher mod is read later and wins
                for archive in glob.glob(glob.escape(root) + "/*.ba2"):
                    self.index(archive)
        if (at := self.archived.get(path.lower())) is None:
            raise SystemExit(f"the profile has no {path}")
        archive, offset, packed, size = at
        with open(archive, "rb") as f:
            f.seek(offset)
            raw = f.read(packed or size)
        return zlib.decompress(raw) if packed else raw

    def index(self, archive):
        with open(archive, "rb") as f:
            _, _, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
            if kind != b"GNRL":
                return
            entries = f.read(36 * count)
            f.seek(names_at)
            for i in range(count):
                name = f.read(struct.unpack("<H", f.read(2))[0]).decode("latin1").replace("\\", "/").lower()
                self.archived[name] = (archive, *struct.unpack_from("<QII", entries, 36 * i + 16))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mo2", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(os.path.join(HERE, "parts.json"), encoding="utf-8") as f:
        parts = json.load(f)
    profile = Profile(a.mo2, a.profile)
    records = {}
    for source in sorted({o["record_in"] for o in parts["options"]}):
        wanted = {(o["plugin"].lower(), int(o["id"], 16)) for o in parts["options"] if o["record_in"] == source}
        if not (path := profile.loose(source)):
            raise SystemExit(f"the profile has no {source}")
        records.update(read_records(path, wanted))
    mats = os.path.join(a.out, "materials", "IronMan", "Recolor")
    textures = os.path.join(a.out, "textures", "IronMan", "Recolor")
    os.makedirs(mats, exist_ok=True)
    os.makedirs(textures, exist_ok=True)
    for name, how in parts["materials"].items():
        original = profile.read(f"materials/{how.get('copy_of', name)}")
        if "copy_of" in how:                 # the gun mod's own material under a path only the handguards use
            write(a.out, f"materials/{name}", original)
        for n, (color, _, _) in enumerate(c for c in COLORS if c[2]):
            with open(os.path.join(mats, f"{slug(name)}_{color}.bgsm"), "wb") as f:
                f.write(material(original, name, n))
        with open(os.path.join(textures, f"{slug(name)}_lut.dds"), "wb") as f:
            f.write(table(how))
    for mesh, renamed in parts["meshes"].items():
        write(a.out, mesh, repoint(profile.read(mesh), renamed))
    with open(os.path.join(a.out, PLUGIN), "wb") as f:
        f.write(plugin(parts, records, profile.load_order))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
