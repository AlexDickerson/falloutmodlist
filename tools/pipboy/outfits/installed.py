"""The sleeve builds again, from the meshes that are installed (another body, or another mod's edits).

Put the winning files under SLEEVES_WORK/installed/Meshes; the results land in SLEEVES_WORK/ready-installed."""
import hashlib, json, re, sys
from lib import *
from sleeves import first_person, Skip
from thirdall import third_person
from donors import donors
src = WORK / "installed" / "Meshes"
out = WORK / "ready-installed"
SKIPPED = r"leatherarmour[\\/]leather(male|male1st|female1st)\.nif$"       # the bare arm may be intended
donor = donors()
result = {}
for f in sorted(src.rglob("*.nif")):
    p = f.relative_to(src).as_posix()
    data = f.read_bytes()
    s = sides(data)
    r = result[p] = {"source_md5": hashlib.md5(data).hexdigest(), "left": s["left"], "right": s["right"]}
    first = "1st" in p.lower()
    if re.search(SKIPPED, p):
        r["skipped"] = "bare left arm may be intended"
        continue
    if not (s["left"] > 15 and s["right"] > 33 and s["right"] - s["left"] > 3):
        r["skipped"] = "left sleeve is not really short"
        continue
    try:
        new, done = (first_person(Nif, data, donor) if first else third_person(data, donor))
        assert Nif(new).out() == new
    except Exception as e:
        r["skipped"] = str(e) if isinstance(e, Skip) else repr(e)
        continue
    target = out / "Meshes" / p
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new)
    r.update(md5=hashlib.md5(new).hexdigest(), done=done)
json.dump(result, open(WORK / "installed.json", "w"), indent=1)
for p, r in result.items():
    print(p.replace("capitalwasteland/", "cw/"), r["left"], r["right"], r.get("skipped") or r["done"])
print(sum("md5" in r for r in result.values()), "built of", len(result))
