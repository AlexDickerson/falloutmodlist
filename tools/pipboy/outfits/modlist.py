"""Which mods the outfit meshes that aren't in the base game come from."""
import json, collections, csv
from lib import WORK
import os
from pathlib import Path
S = json.load(open(WORK / "survey.json"))
M = json.load(open(WORK / "measure.json"))
rows = list(csv.DictReader(open(Path(os.environ["SLEEVES_PLUGINS"]) / "manifest.tsv", encoding="utf-8-sig"), delimiter="\t"))
mod = {r["plugin"].lower(): r["mod"] for r in rows}
wanted = {}
for p, v in M.items():
    if not v.get("absent") or v["slot"] not in ("MOD4", "MOD5"):
        continue
    if not any(int(a.rsplit("|", 1)[1], 16) & 8 for a in v["armo"]):
        continue
    plugins = {k.split("|")[0] for k, a in S["arma"].items() if p in a["models"].values()}
    wanted[p] = sorted(plugins)
by = collections.Counter(x for ps in wanted.values() for x in ps[:1])
for plugin, n in by.most_common():
    print(f"{n:4d}  {plugin}  <- {mod.get(plugin, '?')}")
print(len(wanted), "meshes")
json.dump(wanted, open(WORK / "wanted.json", "w"), indent=1)
