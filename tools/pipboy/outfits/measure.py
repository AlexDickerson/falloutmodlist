"""Every outfit that can appear: how far each sleeve of its meshes reaches. Writes measure.json."""
import json
from lib import *

S = json.load(open(WORK / "survey.json"))


HUMAN = "fallout4.esm|013746"
out, seen = {}, {}
for key, a in S["armo"].items():
    if a["flags"] & 4 or key not in S["used"]:
        continue
    if not a["slots"] & 0b1111111000000000000000000 and not a["slots"] & (1 << 3 | 1 << 6 | 1 << 7 | 1 << 11 | 1 << 12):
        continue
    for addon in a["addons"]:
        aa = S["arma"].get(addon)
        if not aa or aa["race"] != HUMAN:
            continue
        for slot, path in aa["models"].items():
            if path not in seen:
                data = mesh(path)
                try:
                    seen[path] = sides(data) if data else None
                except Exception as e:
                    seen[path] = {"error": repr(e)}
            out.setdefault(path, {"slot": slot, "armo": [], **(seen[path] or {"absent": True})})["armo"].append(f"{a['edid']}|{key}|{a['plugin']}|{a['slots']:x}")
json.dump(out, open(WORK / "measure.json", "w"), indent=1)
short = {p: m for p, m in out.items() if "left" in m and m["right"] > 20 and m["right"] - m["left"] > 3}
print("meshes", len(out), "absent from base and DLC", sum("absent" in m for m in out.values()), "errors", sum("error" in m for m in out.values()), "short left", len(short))
for p, m in sorted(short.items()):
    print(m["slot"], p, m["left"], m["right"], m["pipboy"], m["armo"][0].split("|")[0], len(m["armo"]))
