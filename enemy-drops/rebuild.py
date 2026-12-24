"""Rebuild the enemy drops page from the live load order. Reads the modlist, writes only here.

usage: rebuild.py <MO2 root> <game Data folder> [profile]

Writes site/data.js next to site/index.html and site/calc.js. Open site/index.html to see it.
Enemy types come from groups.json: [group, [[label, editor ID], ...]].
"""
import json
import os
import re
import sys

import extract

HERE = os.path.dirname(os.path.abspath(__file__))


def kind(r, records):
    t = r["t"]
    if t == "WEAP":
        words = " ".join(records[k].get("e", "") for k in r.get("kw", []) if k in records)
        if re.search(r"WeaponType(\w*Grenade|\w*Mine\b|Thrown|Molotov)", words):
            return "boom"
        if re.search(r"WeaponType(Melee|HandToHand|Unarmed)", words):
            return "melee"
        return "gun"
    return {"ARMO": "wear", "AMMO": "ammo", "ALCH": "aid"}.get(t, "misc")


def links(r):
    t = r["t"]
    if t in ("LVLI", "LVLN"):
        yield from (e[1] for e in r.get("x", []))
        yield r.get("g")
    elif t == "NPC_":
        yield from (i[0] for i in r.get("inv", []))
        yield from r.get("ta", [])
        yield from (r.get("tpl"), r.get("die"), r.get("out"))
    elif t == "OTFT":
        yield from r.get("x", [])
    elif t == "WEAP":
        yield r.get("ammo")


def main(mo2, data, profile="Simple Ammo Switch"):
    raw = os.path.join(HERE, "records.json")
    extract.main(mo2, data, profile, raw)
    with open(raw, encoding="utf-8") as f:
        d = json.load(f)
    records = d["records"]
    with open(os.path.join(HERE, "groups.json"), encoding="utf-8") as f:
        wanted = json.load(f)
    by_edid = {r["e"].lower(): k for k, r in records.items()
               if r.get("e") and r["t"] in ("NPC_", "LVLN", "LVLI")}
    groups, lost = [], []
    for name, rows in wanted:
        lost += [e for _, e in rows if e.lower() not in by_edid]
        groups.append([name, [[l, by_edid[e.lower()]] for l, e in rows if e.lower() in by_edid]])

    runtime = [k for l in d["robco"] if l["ok"] for k in [a[1] for a in l["adds"]]]
    quests = {k: r for k, r in records.items() if r["t"] == "QUST" and r.get("qf", 0) & 1
              and isinstance(r.get("vm"), list)
              and any(s["props"].get("LeveledListData") for s in r["vm"])}
    for q in quests.values():
        runtime += [x["FormToAdd"] for s in q["vm"] for x in s["props"].get("LeveledListData") or []
                    if x and x.get("FormToAdd")]
    keep, todo = {}, [k for _, rows in groups for _, k in rows] + runtime
    while todo:
        k = todo.pop()
        if k in keep or k not in records:
            continue
        r = dict(records[k])
        keep[k] = r
        todo += [x for x in links(r) if x]
        if r["t"] in ("WEAP", "ARMO", "AMMO", "ALCH", "MISC", "KEYM", "BOOK", "NOTE"):
            r["k"] = kind(r, records)
        if r["t"] == "WEAP":
            r = keep[k]
        for unused in ("kw", "dn", "slots", "vm", "kc", "epic", "fac", "race", "lo", "hi", "lvl", "f" if
                       r["t"] == "NPC_" else "-", "af", "pa"):
            r.pop(unused, None)
        if r["t"] != "NPC_":
            r.pop("tpl", None)
    for k, q in quests.items():
        keep[k] = {"t": "QUST", "e": q.get("e"), "qf": q["qf"], "p": q["p"],
                   "vm": [{"props": {"LeveledListData": s["props"].get("LeveledListData")}} for s in q["vm"]]}
    out = {"built": d["built"], "profile": profile, "plugins": len(d["plugins"]),
           "unleveled": d["unleveled"], "robco": d["robco"], "groups": groups, "records": keep}
    text = json.dumps(out, separators=(",", ":"), ensure_ascii=True).replace('},"', '},\n"')
    with open(os.path.join(HERE, "site", "data.js"), "w", encoding="utf-8") as f:
        f.write("window.DROPS=" + text + ";\n")
    print(f"{sum(len(r) for _, r in groups)} enemy types, {len(keep)} records kept, {len(text) >> 10} KB")
    unread = [l["line"] for l in d["robco"] if not l["ok"]]
    if unread:
        print("RobCo lines not understood:", unread)
    if lost:
        print("editor IDs not found:", lost)


if __name__ == "__main__":
    main(*sys.argv[1:4])
