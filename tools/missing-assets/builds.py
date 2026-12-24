"""List built-in gun builds holding parts that nothing in the build offers a slot for.

A gun without its receiver shows only the parts that attach to the gun itself. Reads plugins only,
so it runs on a folder of plugin copies: --plugins (with loadorder.txt and plugins.txt) and --base
(a folder with the base game's .esm files).
"""
import argparse
import os
import struct

import esp

ap = argparse.ArgumentParser()
ap.add_argument("--plugins", required=True)
ap.add_argument("--base", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


def omod(p, b):
    """DATA of an OMOD: its attach point, the slots it offers and the parts it includes."""
    inc = u32(b, 0)
    count = u32(b, 20)
    slots = [p.key(u32(b, 24 + 4 * i)) for i in range(count)]
    pos = 24 + 4 * count
    pos += 4 + 8 * u32(b, pos)
    return p.key(u32(b, 16)), slots, [p.key(u32(b, pos + 7 * i)) for i in range(inc)]


def template(p, b):
    """OBTS: minimum level, maximum level, default flag and parts of one build."""
    pos = 16 + 4 * b[15] + 2
    return {"levels": (b[8], b[10]), "default": b[14],
            "parts": [p.key(u32(b, pos + 7 * i)) for i in range(u32(b, 0))]}


active = {l[1:].lower() for l in esp.lines(os.path.join(a.plugins, "plugins.txt")) if l[0] == "*"}
order = [n for n in esp.lines(os.path.join(a.plugins, "loadorder.txt"))
         if n.lower() in active or n in esp.BASE]
files = {}
for folder in (a.base, a.plugins):
    for f in os.listdir(folder):
        files[f.lower()] = os.path.join(folder, f)
absent = [n for n in order if n.lower() not in files]
loaded = [esp.Plugin(files[n.lower()], n) for n in order if n.lower() in files]
loaded.sort(key=lambda p: not p.esm)

guns, parts, names = {}, {}, {}
for p in loaded:
    for sig, form, flags, at, size in p.records({"WEAP", "OMOD", "KYWD"}):
        key = p.key(form)
        rec = {"edid": "", "name": "", "model": "", "slots": [], "builds": [], "plugin": p.display}
        for s, b in esp.subs(p.data(flags, at, size)):
            if s == "EDID":
                rec["edid"] = b.rstrip(b"\0").decode("cp1252")
            elif s == "FULL" and not p.localized:
                rec["name"] = p.text(b)
            elif s == "MODL":
                rec["model"] = b.rstrip(b"\0").decode("cp1252")
            elif s == "APPR":
                rec["slots"] = [p.key(u32(b, i)) for i in range(0, len(b) - 3, 4)]
            elif s == "OBTS" and sig == "WEAP":
                rec["builds"].append(template(p, b))
            elif s == "DATA" and sig == "OMOD":
                rec["at"], rec["slots"], rec["includes"] = omod(p, b)
        names[key] = rec["edid"]
        {"WEAP": guns, "OMOD": parts}.get(sig, {})[key] = rec


def expand(keys, seen):
    for k in keys:
        if k in parts and k not in seen:
            seen.append(k)
            expand(parts[k].get("includes", []), seen)
    return seen


rows = []
for key, gun in guns.items():
    for n, build in enumerate(gun["builds"]):
        have = expand(build["parts"], [])
        offered = set(gun["slots"])
        reached, grew = set(), True
        while grew:
            grew = False
            for k in have:
                if k not in reached and parts[k].get("at") in offered:
                    reached.add(k)
                    offered |= set(parts[k]["slots"])
                    grew = True
        lost = [k for k in have if k not in reached and parts[k]["model"]]
        unknown = [k for k in build["parts"] if k and k not in parts]
        if lost or unknown:
            rows.append([gun["name"], gun["edid"], "%s:%06X" % key, gun["plugin"], n, build["default"],
                         len([k for k in reached if parts[k]["model"]]),
                         ", ".join(f"{parts[k]['edid']} [{names.get(parts[k]['at'], parts[k]['at'])}]" for k in lost),
                         ", ".join("%s:%06X" % k for k in unknown)])

os.makedirs(a.out, exist_ok=True)
with open(os.path.join(a.out, "builds.tsv"), "w", encoding="utf-8") as f:
    f.write("gun\teditor id\tform\tlast edited by\tbuild\tdefault\tattached models\tparts with no slot\tunknown parts\n")
    for r in sorted(rows, key=lambda r: (r[3].lower(), r[1])):
        f.write("\t".join(map(str, r)) + "\n")
print(len(loaded), "plugins,", len(guns), "guns,", sum(len(g["builds"]) for g in guns.values()), "builds,",
      len(rows), "with parts that can't attach; plugins not found:", absent)
