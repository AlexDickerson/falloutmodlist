"""Makes items.json for build.py.

usage: items.py <records.json of the content tracker page> <outfits.csv of tools/armor-tiers> <items.json>

It adds to each outfit the loose pieces it is made of, so that picking one up finds the outfit's page too.
"""
import csv
import json
import sys

records, outfits, out = sys.argv[1:]
with open(outfits, encoding="utf-8-sig", newline="") as f:
    pieces = {"ironmanoutfits.esp|000" + r["id"].upper(): (r["pieces"] + " " + r["accessories"]).split() for r in csv.DictReader(f)}
with open(records, encoding="utf-8") as f:
    items = json.load(f)
for i in items:
    if pieces.get(i.get("k")):
        i["pieces"] = pieces[i["k"]]
with open(out, "w", encoding="utf-8") as f:
    json.dump(items, f, separators=(",", ":"))
print(sum("pieces" in i for i in items), "outfits with pieces")
