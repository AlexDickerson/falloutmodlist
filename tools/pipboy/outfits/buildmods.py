import hashlib, json, re
from lib import *
from sleeves import first_person, Skip
from donors import donors
M = json.load(open(WORK / "mods.json"))
wanted = json.load(open(WORK / "wanted.json"))
donor = donors()
out = OUT
result = {}
for p, v in sorted(M.items()):
    if "left" not in v or not (v["left"] > 15 and v["right"] > 33 and v["right"] - v["left"] > 3):
        continue
    if re.search(r"antagonizer|survivalistoutfit|veteranoutfit", p):
        result[p] = {"skipped": "asymmetric by design: one arm has armour, a cybernetic arm or its own sleeve"}
        continue
    try:
        data, done = first_person(Nif, (WORK / "mod-originals" / relative(p)).read_bytes(), donor)
        assert Nif(data).out() == data
    except Exception as e:
        result[p] = {"skipped": str(e) if isinstance(e, Skip) else repr(e)}
        print("SKIP", p.rsplit("\\", 1)[1], result[p]["skipped"])
        continue
    target = out / "Meshes" / relative(p)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    result[p] = {"md5": hashlib.md5(data).hexdigest(), "done": done, "source": v["source"], "plugin": wanted[p][0]}
json.dump(result, open(WORK / "builtmods.json", "w"), indent=1)
print("built", sum("md5" in r for r in result.values()), "skipped", sum("skipped" in r for r in result.values()))
