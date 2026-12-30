"""Fail when an installed gun, armor piece or ammo is in no box of the installed range.

    python coverage.py --data "<game Data>" --copy "<live-plugin snapshot>"            the installed range
    python coverage.py --data "<game Data>" --copy "<snapshot>" --cell ready           a fresh build

What is missing also goes to newgear.json beside this script, which testkit.py adds to
every round's kit. Run it before rebuilding, or that list is never written.
The one-piece outfits of IronManOutfits.esp are checked too. Their boxes are in
GearTestOutfits.esp, which the outfit scripts make (tools/outfits), not build.py.
So are the plugins listed in own-boxes.txt (see scan.own_boxed).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import esp
import scan
from build import sort_gear

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKED = {"WEAP": 1, "ARMO": 1, "AMMO": 500}        # type -> count in the kit


def boxed(paths):
    found = set()
    for path in paths:
        p = esp.Plugin(path, os.path.basename(path))
        for sig, form, flags, off, size in p.records(("CONT",)):
            for name, raw in esp.subs(p.data(flags, off, size)):
                if name == "CNTO":
                    plugin, item = p.key(int.from_bytes(raw[:4], "little"))
                    found.add((plugin.lower(), item))
    return found


def own_boxed(plugins):
    """Items scan.py leaves out because their plugin has a box plugin of its own."""
    found = {}
    names = scan.own_boxed()
    for p in plugins:
        if p.name in names:
            for sig, form, flags, off, size in p.records(tuple(CHECKED)):
                rec = scan.parse(p, sig, form, flags, p.data(flags, off, size))
                if rec["name"] and not flags & (4 | 0x20):     # not hidden or deleted
                    found[p.name, form & 0xFFFFFF] = rec
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--copy", required=True, help="the snapshot scan.py reads; refresh it after an install")
    ap.add_argument("--cell", help="folder with GearTest*.esp; default: the active ones in --copy")
    ap.add_argument("--newgear", default=os.path.join(HERE, "newgear.json"))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "gear.json")
        subprocess.run([sys.executable, os.path.join(HERE, "scan.py"), "--copy", a.copy, "--data", a.data,
                        "--out", out], check=True)
        with open(out) as f:
            gear = json.load(f)
    if gear["missing"]:
        sys.exit(f"the load order names plugins that aren't there: {gear['missing']}")
    plugins = esp.load_order(None, a.data, None, copy=a.copy)[0]
    cell = {p.name: p.path for p in plugins if p.name.startswith("geartest")}
    if a.cell:                  # a fresh build replaces the installed files of the same name
        fresh = {f.lower(): os.path.join(a.cell, f) for f in os.listdir(a.cell)
                 if f.lower().startswith("geartest") and f.lower().endswith(".esp")}
        if not fresh:
            sys.exit(f"no GearTest plugin in {a.cell}")
        cell.update(fresh)
    if not cell:
        sys.exit("no GearTest plugin found")

    names = {p["name"].lower(): p["name"] for p in gear["plugins"]}
    lockers, _ = sort_gear(gear)
    want = {(r["key"][0].lower(), r["key"][1]): r for _, _, items in lockers for r, _ in items if r["type"] in CHECKED}
    want.update(own_boxed(plugins))
    names.update({p.name: p.display for p in plugins})
    have = boxed(cell.values())
    missing = {k: r for k, r in want.items() if k not in have}
    if not missing:
        print(f"all {len(want)} guns, armor and ammo are boxed")
        return

    kit = dict(missing)
    for r in missing.values():          # a new gun brings its round, even an old one
        key = r.get("ammo") and (r["ammo"][0].lower(), r["ammo"][1])
        if r["type"] == "WEAP" and key in want:
            kit[key] = want[key]
    entries = []
    for (plugin, item), r in sorted(kit.items(), key=lambda kv: (kv[1]["type"], kv[1]["name"])):
        count = 25 if r["type"] == "WEAP" and r.get("anim") in (10, 11) else CHECKED[r["type"]]
        entries.append({"plugin": names.get(plugin, plugin), "id": "%06X" % item, "count": count, "label": r["name"]})
    with open(a.newgear, "w", encoding="utf-8", newline="\n") as f:
        json.dump([{"title": "New gear", "items": [], "kit": entries}], f, indent=1)
    for (plugin, _), r in sorted(missing.items()):
        print(f"MISSING {r['type']} {r['name']} ({plugin})")
    print(f"{len(missing)} not boxed; kit list written to {a.newgear}. Rebuild the range.")
    sys.exit(1)


if __name__ == "__main__":
    main()
