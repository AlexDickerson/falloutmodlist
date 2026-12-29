"""Makes items.json for build.py.

usage: items.py <records.json of the content tracker page> <outfits.csv of tools/armor-tiers> <items.json> [removal.json]

removal.json lists the guns taken out of the list; they get no page. A gun's round that has no record gets one.

It adds to each outfit the loose pieces it is made of, so that picking one up finds the outfit's page too.
"""
import csv
import json
import sys

records, outfits, out, *removal = sys.argv[1:]
with open(outfits, encoding="utf-8-sig", newline="") as f:
    pieces = {"ironmanoutfits.esp|000" + r["id"].upper(): (r["pieces"] + " " + r["accessories"]).split() for r in csv.DictReader(f)}
with open(records, encoding="utf-8") as f:
    items = json.load(f)
for path in removal:
    with open(path, encoding="utf-8") as f:
        gone = {f"{g['plugin']}|{g['form']}".lower() for g in json.load(f)["removed_guns"]}
    items = [i for i in items if i["kind"] != "gun" or i["k"].lower() not in gone]
# Guns added to the list after records.json was made
ADDED = [("remington870.esp|000015", "Remington 870", "12 Gauge Shell", "shotgun"), ("[bfv]m1918bar.esp|000F99", "Browning M1918 BAR", ".30-06 Round", "lmg")]
have = {i.get("k") for i in items}
items += [{"k": k, "kind": "gun", "n": n, "round": r, "type": t} for k, n, r, t in ADDED if k not in have]
known = {i["n"] for i in items if i["kind"] == "ammo"}
new = sorted({i["round"] for i in items if i["kind"] == "gun" and i["round"]} - known)
items += [{"k": "round|" + n, "kind": "ammo", "n": n} for n in new]
for i in items:
    if pieces.get(i.get("k")):
        i["pieces"] = pieces[i["k"]]
with open(out, "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(i, separators=(",", ":")) for i in items) + "\n]\n")  # a line each, to add one by hand
print(sum(i["kind"] == "gun" for i in items), "guns, new rounds:", new, "-", sum("pieces" in i for i in items), "outfits with pieces")
