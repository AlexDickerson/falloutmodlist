"""Build IronManSights.esp: camera offsets and zoom of sights, so guns line up and look alike when aimed.

usage: build.py <plugins folder> <base game folder> <output folder>

The plugins folder is a copy of the live list's plugins, with plugins.txt and loadorder.txt. The base game folder holds
the masters. Every record is a copy of the one that wins in the load order, so put the plugin after all of its sources.
"""
import csv
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "missing-assets"))
import esp

NAME = "IronManSights.esp"
BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
OFFSET = {"x": 70, "y": 71, "z": 72}    # weapon properties: right, closer, camera up
ZOOM = 49                               # weapon property: zoom while aiming, 1.0 = none
SET, ADD, FLOAT, FORM = 0, 2, 1, (4, 6)
PLAIN = {"EDID", "MODL", "MODT", "MODC", "MODF", "NAM1", "FLTR"}
FORMS = {"MNAM", "FNAM", "MODS", "LNAM"}


def load_order(plugins, base):
    on = {l[1:].lower() for l in esp.lines(os.path.join(plugins, "plugins.txt")) if l[0] == "*"}
    files = {f.lower(): os.path.join(plugins, f) for f in os.listdir(plugins)}
    names = [n for n in esp.lines(os.path.join(plugins, "loadorder.txt")) if n.lower() in on and n.lower() != NAME.lower()]
    missing = [n for n in names if n.lower() not in files and n not in BASE]
    if missing:
        print("not in the copy, so not looked at:", *missing)
    out = [esp.Plugin(os.path.join(base, n), n) for n in BASE if os.path.exists(os.path.join(base, n))]
    out += [esp.Plugin(files[n.lower()], n) for n in names if n.lower() in files and n not in BASE]
    return sorted(out, key=lambda p: not p.esm)


def field(sig, data):
    if len(data) > 0xFFFF:
        return b"XXXX" + struct.pack("<HI", 4, len(data)) + sig.encode() + b"\0\0" + data
    return sig.encode() + struct.pack("<H", len(data)) + data


def moved(props, move):
    """The property list with the camera moved by {70: x, 71: y, 72: z} and the zoom set to {49: zoom}."""
    out, left = [], dict(move)
    zoom = left.pop(ZOOM, None)
    if zoom:
        props = [raw for raw in props if struct.unpack_from("<H", raw, 8)[0] != ZOOM]
    for raw in props:
        prop = struct.unpack_from("<H", raw, 8)[0]
        if prop in left and raw[0] == FLOAT and raw[4] in (SET, ADD):
            raw = raw[:12] + struct.pack("<f", struct.unpack_from("<f", raw, 12)[0] + left.pop(prop)) + raw[16:]
        out.append(raw)
    out += [struct.pack("<B3xB3xH2xffI", FLOAT, ADD, prop, by, 0, 0) for prop, by in left.items()]
    return out + ([struct.pack("<B3xB3xH2xffI", FLOAT, SET, ZOOM, zoom, 0, 0)] if zoom else [])


class Writer:
    def __init__(self):
        self.masters = set()
        self.index = None

    def form(self, plugin, raw):
        value = struct.unpack("<I", raw)[0]
        if not value:
            return raw
        owner, number = plugin.key(value)
        self.masters.add(owner)
        return struct.pack("<I", (self.index[owner] << 24 if self.index else 0) | number)

    def forms(self, plugin, raw):
        return b"".join(self.form(plugin, raw[i:i + 4]) for i in range(0, len(raw), 4))

    def data(self, plugin, b, move):
        includes, count = struct.unpack_from("<II", b, 0)
        slots = struct.unpack_from("<I", b, 20)[0]
        at = 24 + 4 * slots
        out = b[8:16] + self.form(plugin, b[16:20]) + b[20:24] + self.forms(plugin, b[24:at])
        size = 4 + 8 * struct.unpack_from("<I", b, at)[0]
        out += b[at:at + size]
        at += size
        for _ in range(includes):
            out += self.form(plugin, b[at:at + 4]) + b[at + 4:at + 7]
            at += 7
        if len(b) - at != 24 * count:
            raise SystemExit("a part's data has an unknown layout")
        props = moved([b[at + 24 * i:at + 24 * i + 24] for i in range(count)], move)
        for raw in props:
            out += raw[:12] + (self.form(plugin, raw[12:16]) if raw[0] in FORM else raw[12:16]) + raw[16:]
        return struct.pack("<II", includes, len(props)) + out

    def part(self, key, plugin, flags, body, move):
        out = b""
        for sig, data in esp.subs(body):
            if sig in ("FULL", "DESC"):
                data = plugin.text(data).encode("cp1252") + b"\0" if plugin.localized else data
            elif sig in FORMS:
                data = self.forms(plugin, data)
            elif sig == "DATA":
                data = self.data(plugin, data, move)
            elif sig not in PLAIN:
                raise SystemExit(f"unknown field {sig}")
            out += field(sig, data)
        return self.record(b"OMOD", key, flags, out)

    def zoom(self, key, plugin, flags, body, zoom):
        out = b""
        for sig, data in esp.subs(body):
            if sig == "GNAM":                   # zoom, overlay, image space, camera offset
                data = struct.pack("<f", zoom) + data[4:8] + self.form(plugin, data[8:12]) + data[12:]
            elif sig != "EDID":
                raise SystemExit(f"unknown field {sig}")
            out += field(sig, data)
        return self.record(b"ZOOM", key, flags, out)

    def record(self, sig, key, flags, out):
        self.masters.add(key[0])
        form = (self.index[key[0]] << 24 if self.index else 0) | key[1]
        return sig + struct.pack("<IIIIHH", len(out), flags & ~0x40000, form, 0, 131, 0) + out


def table(name, column):
    out = {}
    for row in csv.DictReader(open(os.path.join(HERE, name), encoding="utf-8"), delimiter="\t"):
        plugin, number = row[column].split(":")
        out[plugin, int(number, 16)] = row
    return out


def group(sig, records):
    return b"GRUP" + struct.pack("<I", 24 + len(records)) + sig + bytes(12) + records if records else b""


def main():
    plugins, base, out = sys.argv[1:4]
    moves = {}
    for key, row in table("moves.tsv", "part").items():
        moves[key] = {OFFSET[a]: float(row[a]) for a in OFFSET if float(row[a])}
        if row["zoom"]:
            moves[key][ZOOM] = float(row["zoom"])
    zooms = {key: float(row["zoom"]) for key, row in table("zooms.tsv", "record").items()}
    order, win, view = load_order(plugins, base), {}, {}
    for plugin in order:
        for _, form, flags, at, size in plugin.records({"OMOD", "ZOOM"}):
            key = plugin.key(form)
            if key in moves:
                win[key] = plugin, flags, plugin.data(flags, at, size)
            elif key in zooms:
                view[key] = plugin, flags, plugin.data(flags, at, size)
    missing = set(moves) - set(win) | set(zooms) - set(view)
    if missing:
        raise SystemExit(f"records not found: {sorted(missing)}")
    w = Writer()
    build = lambda: (group(b"ZOOM", b"".join(w.zoom(k, *view[k], zooms[k]) for k in sorted(view)))
                     + group(b"OMOD", b"".join(w.part(k, *win[k], moves[k]) for k in sorted(win))))
    build()                                     # finds the masters
    masters = [p for p in order if p.name.lower() in w.masters]
    if len(masters) != len(w.masters):
        raise SystemExit("a master is missing")
    w.index = {p.name.lower(): i for i, p in enumerate(masters)}
    groups = build()
    head = field("HEDR", struct.pack("<fII", 1.0, len(win) + len(view) + bool(win) + bool(view), 0x800)) + field("CNAM", b"Iron Man\0")
    head += b"".join(field("MAST", p.display.encode() + b"\0") + field("DATA", bytes(8)) for p in masters)
    data = b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head
    data += groups
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, NAME), "wb") as f:
        f.write(data)
    print(NAME, len(data), hashlib.md5(data).hexdigest(), f"{len(win)} parts, {len(view)} zoom records, {len(masters)} masters")
    print("sources:", *sorted({v[0].name for v in [*win.values(), *view.values()]}))


if __name__ == "__main__":
    main()
