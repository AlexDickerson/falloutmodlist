import hashlib, json, re
from lib import *
from sleeves import Skip
from thirdall import third_person
from donors import donors
M = json.load(open(WORK / "measure.json"))
T = json.load(open(WORK / "modsthird.json")) if (WORK / "modsthird.json").exists() else {}
# one-sided on purpose, or done by sleeve_third.py and third.py
ONESIDED = r"raiderheavy|antagonizer|survivalistoutfit|veteranoutfit|disciple"
DONE = r"armyfatigues\\fatigues[mf]\.nif$"
donor = donors()
result = {}


def short(v):
    return "left" in v and v["left"] > 15 and v["right"] > 33 and v["right"] - v["left"] > 3


todo = [(p, v, mesh(p)) for p, v in M.items() if v["slot"] in ("MOD2", "MOD3") and short(v) and any(int(a.rsplit("|", 1)[1], 16) & 8 for a in v["armo"])]
todo += [(p, v, (WORK / "mod-originals" / relative(p)).read_bytes()) for p, v in T.items() if short(v)]
for p, v, data in sorted(todo, key=lambda t: t[0]):
    if re.search(DONE, p):
        continue
    if re.search(ONESIDED, p):
        result[p] = {"skipped": "one-sided on purpose"}
        continue
    try:
        new, done = third_person(data, donor)
        assert Nif(new).out() == new
    except Exception as e:
        result[p] = {"skipped": str(e) if isinstance(e, Skip) else repr(e)}
        continue
    target = WORK / "ready-third" / "Meshes" / relative(p)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(new)
    result[p] = {"md5": hashlib.md5(new).hexdigest(), "done": done}
json.dump(result, open(WORK / "builtthird.json", "w"), indent=1)
print("built", sum("md5" in r for r in result.values()), "skipped", sum("skipped" in r for r in result.values()))
for p, r in result.items():
    if "skipped" in r:
        print("SKIP", p.rsplit("\\", 1)[1], r["skipped"][:90])
