"""Run after the checklist scripts: takes guns that are cut (removal.json) out of the five game check lists."""
import json
from pathlib import Path

HERE = Path(__file__).parent
R = json.loads((HERE / "removal.json").read_text(encoding="utf-8"))
WHOLE = {p.lower() for p in R["whole_mods"]}
GUNS = {(g["plugin"].lower(), int(g["form"], 16)) for g in R["removed_guns"]}
for n in ("parts", "furniture", "pistols", "ak", "others"):
    f = HERE.parent / "game-checks" / "extra" / f"shared_{n}.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    keep = [g for g in d if g["plugin"].lower() not in WHOLE and (g["plugin"].lower(), int(g["id"], 16)) not in GUNS]
    f.write_text(json.dumps(keep, indent=1), encoding="utf-8")
    print(n, f"{len(keep)} of {len(d)} guns,", sum(len(g["parts"]) for g in keep), "parts; out:", [g["key"] for g in d if g not in keep])
