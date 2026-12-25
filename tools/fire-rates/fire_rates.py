"""Reads how fast each gun's automatic fire animation shoots. Read-only on the modlist and game folders.

    python -B fire_rates.py --tools <missing-assets folder> --mo2 <MO2 folder> --data <game Data> --out <results folder>

Writes only to --out:
- clips.tsv: every first person automatic fire animation, its length in seconds and the times of its shots
- races.tsv: which animation folders a gun gets for which keywords (RACE records)
- guns.tsv: every gun with its keywords, speed and firing data (WEAP records, winning version)
- parts.tsv: gun parts that add one of the keywords in races.tsv (OMOD records)
"""
import argparse
import os
import re
import struct
import sys

ap = argparse.ArgumentParser()
for name in ("tools", "mo2", "data", "out"):
    ap.add_argument("--" + name, required=True)
ap.add_argument("--profile", default="Simple Ammo Switch")
a = ap.parse_args()
sys.path.insert(0, a.tools)
import esp
import files as vf


def clip(b):
    """(length, [(time, event)]) of a Havok animation file."""
    def u(f, o):
        return struct.unpack_from("<" + f, b, o)
    pred = u("H", 0x3E)[0]
    head = 64 + (pred if pred != 0xFFFF else 0)
    sections = {}
    for i in range(u("i", 20)[0]):
        o = head + i * 64
        sections[b[o:o + 19].split(b"\0")[0].decode()] = u("7I", o + 20)
    data, classes = sections["__data__"], sections["__classnames__"]
    base, local, virtual = data[0], {}, {}
    for o in range(base + data[1], base + data[2] - 7, 8):
        at, to = u("iI", o)
        if at >= 0:
            local[at] = to
    for o in range(base + data[3], base + data[4] - 11, 12):
        at, _, to = u("iII", o)
        if at >= 0:
            q = classes[0] + to
            virtual[at] = b[q:b.index(b"\0", q)].decode()
    d = b[base:base + data[1]]

    def v(f, o):
        return struct.unpack_from("<" + f, d, o)
    o = next(at for at, n in virtual.items() if n.startswith("hka") and n.endswith("Animation"))
    events = []
    if o + 40 in local:
        for i in range(v("i", o + 48)[0]):
            q = local[o + 40] + 24 * i
            if q + 8 not in local:
                continue
            for j in range(v("i", q + 16)[0]):
                e = local[q + 8] + 16 * j
                if e + 8 in local:
                    p = local[e + 8]
                    events.append((round(v("f", e)[0], 4), d[p:d.index(b"\0", p)].decode("latin1")))
    return v("f", o + 20)[0], sorted(events)


def ids(plugin, raw):
    return ["%s:%06X" % k for k in map(plugin.key, struct.unpack("<%dI" % (len(raw) // 4), raw)) if k]


def table(name, header):
    f = open(os.path.join(a.out, name), "w", encoding="utf-8")
    f.write("\t".join(header) + "\n")
    return f


os.makedirs(a.out, exist_ok=True)
plugins, missing = esp.load_order(a.mo2, a.data, a.profile)
v = vf.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
print(len(plugins), "plugins,", len(v.index), "files, missing plugins:", missing)

FIRE = re.compile(r"meshes/(actors/(?:character|powerarmor)/_1stperson/animations/.*)/(wpnfireauto[^/]*)\.hkx$")
good = bad = 0
with table("clips.tsv", ("folder", "file", "source", "length", "shots", "other events")) as out:
    for path in sorted(v.index):
        if not (m := FIRE.match(path)):
            continue
        try:
            length, events = clip(v.read(path))
            shots = [t for t, n in events if n.lower().startswith("weaponfire")]
            others = sorted({n for t, n in events if not n.lower().startswith("weaponfire")})
            row = ("%.4f" % length, " ".join("%g" % t for t in shots), "; ".join(others))
            good += 1
        except Exception as error:
            row = ("unreadable", repr(error), "")
            bad += 1
        out.write("\t".join((m[1], m[2], v.index[path][0]) + row) + "\n")
print(good, "clips read,", bad, "unreadable")

names, races, guns, parts = {}, {}, {}, {}
for p in plugins:
    for sig, form, flags, at, size in p.records({"KYWD", "RACE", "WEAP", "OMOD"}):
        fields = list(esp.subs(p.data(flags, at, size)))
        first = {}
        for s, x in fields:
            first.setdefault(s, x)
        key = "%s:%06X" % p.key(form)
        name = first.get("EDID", b"").rstrip(b"\0").decode("cp1252", "replace")
        if sig == "KYWD":
            names[key] = name
        elif sig == "RACE":
            rows, paths, actor, target = [], [], [], []
            for s, x in fields:
                if s == "SAPT":
                    paths.append(x.rstrip(b"\0").decode("cp1252", "replace"))
                elif s == "SAKD":
                    actor += ids(p, x)
                elif s == "STKD":
                    target += ids(p, x)
                elif s == "SRAF":
                    rows.append((struct.unpack_from("<2H", x), paths, actor, target))
                    paths, actor, target = [], [], []
            races[key] = (name, p.name, rows)
        elif sig == "WEAP" and len(first.get("DNAM", b"")) >= 110:
            d = first["DNAM"]
            guns[key] = (name, p.name, d[54], struct.unpack_from("<f", d, 4)[0], struct.unpack_from("<f", d, 24)[0],
                         struct.unpack_from("<f", d, 106)[0], struct.unpack_from("<I", d, 48)[0],
                         struct.unpack_from("<H", d, 52)[0], ids(p, first.get("KWDA", b"")))
        elif sig == "OMOD" and "DATA" in first:
            d = first["DATA"]
            count = struct.unpack_from("<I", d, 4)[0]
            added = []
            for i in range(count if 24 * count <= len(d) else 0):
                q = len(d) - 24 * count + 24 * i
                if struct.unpack_from("<H", d, q + 8)[0] == 31:  # Keywords
                    added += ids(p, d[q + 12:q + 16])
            parts[key] = (name, p.name, added)

used, entries = set(), 0
with table("races.tsv", ("race", "name", "plugin", "role", "perspective", "actor keywords", "target keywords", "folders")) as out:
    for key, (name, plugin, rows) in sorted(races.items()):
        for (role, view), paths, actor, target in rows:
            used.update(target)
            entries += 1
            out.write("\t".join((key, name, plugin, str(role), str(view), " ".join(names.get(k, k) for k in actor),
                                 " ".join(names.get(k, k) for k in target), "|".join(paths))) + "\n")
with table("guns.tsv", ("gun", "name", "plugin", "type", "speed", "delay", "attack seconds", "flags", "capacity", "keywords")) as out:
    for key, g in sorted(guns.items()):
        out.write("\t".join((key, g[0], g[1], str(g[2]), "%g" % g[3], "%g" % g[4], "%g" % g[5], "%X" % g[6], str(g[7]),
                             " ".join(names.get(k, k) for k in g[8]))) + "\n")
with table("parts.tsv", ("part", "name", "plugin", "keywords")) as out:
    for key, (name, plugin, added) in sorted(parts.items()):
        if added := [names.get(k, k) for k in added if k in used]:
            out.write("\t".join((key, name, plugin, " ".join(added))) + "\n")
print(entries, "animation entries in", len(races), "races,", len(guns), "weapons,", len(parts), "parts")
