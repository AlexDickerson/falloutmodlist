"""Collect every item record from the active load order into gear.json. Read-only."""
import argparse
import csv
import json
import os
import struct

import esp

ITEMS = ("WEAP", "ARMO", "AMMO", "ALCH", "MISC", "BOOK", "KEYM", "NOTE")
WANTED = ITEMS + ("KYWD", "OMOD", "FLST", "NPC_")


def u32(raw, at=0):
    return struct.unpack_from("<I", raw, at)[0]


def parse(plugin, sig, form, flags, data):
    fields = {}
    for name, raw in esp.subs(data):
        fields.setdefault(name, raw)
    rec = {"type": sig, "key": plugin.key(form), "flags": flags, "from": plugin.name,
           "edid": fields.get("EDID", b"").rstrip(b"\0").decode("cp1252", "replace"),
           "name": plugin.text(fields["FULL"]) if "FULL" in fields else ""}
    if "KWDA" in fields:
        raw = fields["KWDA"]
        rec["kw"] = [plugin.key(u32(raw, i)) for i in range(0, len(raw) // 4 * 4, 4)]
    if sig == "WEAP" and "DNAM" in fields:
        d = fields["DNAM"]
        rec.update(ammo=plugin.key(u32(d, 0)), wflags=u32(d, 48),
                   dmg=struct.unpack_from("<H", d, 67)[0], anim=d[54])
    if sig == "ARMO":
        rec["slots"] = u32(fields["BOD2"]) if "BOD2" in fields else 0
        rec["race"] = plugin.key(u32(fields["RNAM"])) if "RNAM" in fields else None
        if "FNAM" in fields:
            rec["dr"] = struct.unpack_from("<H", fields["FNAM"])[0]
    if sig == "AMMO" and "DNAM" in fields:
        rec["dmg"] = round(struct.unpack_from("<f", fields["DNAM"], 8)[0], 1)
        rec["aflags"] = fields["DNAM"][4]
    if sig == "ALCH" and "ENIT" in fields:
        rec["aid"] = u32(fields["ENIT"], 4)
    if sig == "FLST":
        rec["list"] = [plugin.key(u32(v)) for k, v in esp.subs(data) if k == "LNAM"]
    if sig == "OMOD" and "LNAM" in fields:
        rec["loose"] = plugin.key(u32(fields["LNAM"]))
    return rec


def own_boxed():
    """Plugins with a box plugin of their own, so build.py must not master them: the outfits, and
    any named in own-boxes.txt beside this script (one per line, kept out of the repository)."""
    names = {"ironmanoutfits.esp"}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "own-boxes.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            names |= {line.strip().lower() for line in f if line.strip()}
    return names


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--mo2", help="the live MO2 folder; blocks installs while it is read")
    src.add_argument("--copy", help="a folder with copies of the mod plugins, plugins.txt and manifest.tsv")
    ap.add_argument("--data", required=True)
    ap.add_argument("--profile", default="New Features")
    ap.add_argument("--out", default="gear.json")
    ap.add_argument("--pending", action="append", default=[],
                    help="a plugin waiting to be installed, used instead of the installed copy")
    a = ap.parse_args()
    # Our own output must not feed the next build.
    plugins, missing = esp.load_order(a.mo2, a.data, a.profile, pending=a.pending, copy=a.copy)
    # Outfits and the plugins in own-boxes.txt have their own boxes.
    # Retired mods stay out even while they are still switched on, or removing them would break the boxes.
    skip = own_boxed() | {"companionstatus.esp"}
    plugins = [p for p in plugins if not p.name.startswith("geartest") and p.name not in skip]
    mods = {}
    if a.copy:
        with open(os.path.join(a.copy, "manifest.tsv"), encoding="utf-8-sig") as f:
            mods = {r["plugin"].lower(): r["mod"] for r in csv.DictReader(f, delimiter="\t")}
    recs, info = {}, []
    for order, p in enumerate(plugins):
        if p.localized and not esp.load_strings(p, a.data):
            print("no strings for", p.name)
        info.append({"name": p.display, "light": p.light, "esm": p.esm,
                     "mod": mods.get(p.name, os.path.basename(os.path.dirname(p.path)))})
        for sig, form, flags, off, size in p.records(WANTED):
            if flags & 0x20:            # deleted
                recs.pop(p.key(form), None)
                continue
            rec = parse(p, sig, form, flags, p.data(flags, off, size))
            recs[rec["key"]] = rec
    with open(a.out, "w") as f:
        json.dump({"plugins": info, "missing": missing, "records": list(recs.values())}, f)
    full = sum(not p.light for p in plugins)
    print(len(plugins), "plugins,", full, "full,", len(plugins) - full, "light; missing", missing)
    print(len(recs), "records")


if __name__ == "__main__":
    main()
