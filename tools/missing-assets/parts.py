"""Find gun parts that are in a gun's build but can't attach, so they don't show in game.

A part's model plugs into a named point ("C-Grip") that another part or the gun must offer ("P-Grip").
The record can be right and every file present, and the part still be missing. Read-only.
"""
import argparse
import os
import struct

import esp
import files as vf
import scan

ap = argparse.ArgumentParser()
ap.add_argument("--mo2", required=True)
ap.add_argument("--data", required=True)
ap.add_argument("--profile", default="Simple Ammo Switch")
ap.add_argument("--out", required=True)
ap.add_argument("--extract", action="append", default=[], help="also copy out loaded models under this path")
ap.add_argument("--also", action="append", default=[], help="a BA2 whose copies of those models to put beside them")
a = ap.parse_args()

plugins, _ = esp.load_order(a.mo2, a.data, a.profile)
data = vf.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
os.makedirs(a.out, exist_ok=True)

weapons, mods = {}, {}
for p in plugins:
    for sig, form, flags, at, size in p.records({"WEAP", "OMOD"}):
        key = p.key(form)
        edid = model = ""
        links, builds = [], []
        for name, raw in esp.subs(p.data(flags, at, size)):
            if name == "EDID":
                edid = p.text(raw) if not p.localized else raw.rstrip(b"\0").decode("cp1252")
            elif name == "MODL" and not model:
                model = raw.rstrip(b"\0").decode("cp1252")
            elif name == "OBTS":
                builds.append((struct.unpack_from("<h", raw, 12)[0], raw[14],
                               [p.key(v) for k, v in scan.template_links(raw) if k == "part" and v]))
            elif name == "DATA" and sig == "OMOD":
                links = [(k, p.key(v)) for k, v in scan.omod_links(raw) if v]
        (weapons if sig == "WEAP" else mods)[key] = (edid, model, links, builds)

cache = {}


def points(model):
    path = vf.norm(model, "meshes") if model else ""
    if path not in cache:
        try:
            cache[path] = vf.connect_points(data.read(path)) if path in data.index else None
        except Exception as e:
            print("UNREADABLE", path, e)
            cache[path] = None
    return cache[path]


def bare(name):
    return name[2:].lower() if name[:2].upper() in ("P-", "C-") else name.lower()


def expand(keys, seen):
    """A build's parts, with the parts that random picks and other grouped parts include."""
    for k in keys:
        if k in mods and k not in seen:
            seen.append(k)
            expand([v for n, v in mods[k][2] if n == "included part"], seen)
    return seen


rows = set()
for edid, model, _, builds in weapons.values():
    for parent, default, listed in builds:
        if 0 <= parent < len(builds):
            listed = listed + builds[parent][2]
        listed = expand(listed, [])
        parts = [(None, edid, model)] + [(k, mods[k][0], mods[k][1]) for k in listed]
        offered = {bare(n) for _, _, m in parts for n in (points(m) or ([], []))[0]}
        slots = {v for k, _, _ in parts if k for n, v in mods[k][2] if n == "parent slot"}
        for k, name, m in parts[1:]:
            found = points(m)
            if found and found[1] and not any(bare(n) in offered for n in found[1]):
                rows.add((edid, name, m, "needs " + ", ".join(found[1]), "offered: " + ", ".join(sorted(offered)),
                          "default" if default else "other"))
            elif found and not found[1]:
                rows.add((edid, name, m, "model has no attach point", "",
                          "default" if default else "other"))
with open(os.path.join(a.out, "parts.tsv"), "w", encoding="utf-8") as f:
    f.write("gun\tpart\tmodel\tfault\tpoints\tbuild\n")
    f.writelines("\t".join(r) + "\n" for r in sorted(rows))
print(len(weapons), "guns,", len(rows), "parts that can't attach")

for prefix in a.extract:
    sources = [("loaded", {n: n for n in data.index}, data.read)]
    for ba2 in a.also:
        arc = vf.Archive(ba2)
        sources.append((os.path.basename(ba2).split(".")[0], {n: i for i, n in enumerate(arc.names)}, arc.read))
    for label, names, read in sources:
        for n, ref in names.items():
            if n.startswith(prefix.lower()):
                path = os.path.join(a.out, "models", label, *n.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(read(ref))
