"""Turn a site folder (FORMAT.md in the project files) into the page's data.json: python -I pack.py <site folder> <data.json>

Applies plan.json if present: its items are drawn as proposals, its refs are added and its remove list is taken out."""
import array
import json
import os
import sys

src, out = sys.argv[1:3]


def load(name, default=None):
    path = os.path.join(src, name)
    if default is not None and not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


site, terrain, objects, plan = load("site.json"), load("terrain.json"), load("objects.json"), load("plan.json", {})
grids = []
for key in ("far", "near"):  # the page draws later grids on top
    g = terrain.get(key)
    if not g:
        continue
    h = array.array("h")
    with open(os.path.join(src, f"terrain_{key}.bin"), "rb") as f:
        h.frombytes(f.read())
    if sys.byteorder == "big":
        h.byteswap()
    assert len(h) == g["cols"] * g["rows"], f"terrain_{key}.bin does not match terrain.json"
    grids.append({"x0": g["origin"][0], "y0": g["origin"][1], "step": g["step"], "cols": g["cols"], "rows": g["rows"], "h": h.tolist()})

bases = {**objects["bases"], **plan.get("bases", {})}
removed = set(plan.get("remove", []))
shown, skipped = [], 0
for r in objects["refs"] + plan.get("refs", []):
    b = bases.get(r["base"])
    if r["id"] in removed or (b and (b["category"] == "marker" or b.get("model", "").lower().startswith("sky\\"))):
        continue
    if not b or not b.get("bounds"):
        skipped += 1
        continue
    x0, y0, z0, x1, y1, z1 = b["bounds"]
    name, category = b["edid"], b["category"]
    if category == "other" and name.startswith("Tree"):
        category = "tree"
    elif category == "other" and name.startswith("RockCluster"):
        category = "rock"
    shown.append({"id": r["id"], "base": name, "category": category,
                  "x": round(r["pos"][0]), "y": round(r["pos"][1]), "z": round(r["pos"][2]),
                  "rx": round(r["rot"][0], 3), "ry": round(r["rot"][1], 3), "rz": round(r["rot"][2], 3),
                  "scale": r.get("scale", 1), "min": [x0, y0, z0], "max": [x1, y1, z1]})

xs, ys = zip(*site["boundary"])
site["bounds"] = [min(xs), min(ys), max(xs), max(ys)]
for door in site.get("doors", []):
    door.update(x=door["pos"][0], y=door["pos"][1], z=door["pos"][2], label=door.get("label") or site["name"])
with open(out, "w", encoding="utf-8") as f:
    json.dump({"site": site, "grids": grids, "objects": shown, "plan": plan.get("items", [])}, f, separators=(",", ":"))
print(len(shown), "objects,", skipped, "without bounds,", len(grids), "grids,", os.path.getsize(out) // 1024, "KB")
