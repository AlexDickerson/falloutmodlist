import hashlib, json, struct
from lib import *
from lib import _index
from sleeves import first_person, Skip
M = json.load(open(WORK / "measure.json"))
out = OUT
DONE = {r"armor\armyfatigues\fatiguesm1stperson.nif"}


from donors import donors
donor = donors()
print("donor bones", len(donor))
result = {}
for p, v in sorted(M.items()):
    if "left" not in v or v["slot"] not in ("MOD4", "MOD5") or p in DONE or not (v["left"] > 15 and v["right"] > 33 and v["right"] - v["left"] > 3):
        continue
    if "raiderheavy" in p:
        result[p] = {"skipped": "asymmetric by design: mirrored, the left arm is a glove without a forearm"}
        continue
    try:
        data, done = first_person(Nif, mesh(p), donor)
    except Skip as e:
        result[p] = {"skipped": str(e)}
        print("SKIP", p, e)
        continue
    target = out / "Meshes" / relative(p)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    check = Nif(data)
    assert check.out() == data
    result[p] = {"md5": hashlib.md5(data).hexdigest(), "done": done, "armo": v["armo"]}
json.dump(result, open(WORK / "built.json", "w"), indent=1)
print("built", sum("md5" in r for r in result.values()), "skipped", sum("skipped" in r for r in result.values()))
