"""The third person meshes of the mod outfits, from the unpacked downloads, measured like the first person ones."""
import collections
import hashlib
import json
import zlib

from lib import *

M = json.load(open(WORK / "measure.json"))
want = {p for p, v in M.items() if v.get("absent") and v["slot"] in ("MOD2", "MOD3") and any(int(a.rsplit("|", 1)[1], 16) & 8 for a in v["armo"])}
found = collections.defaultdict(dict)


def add(rel, data, source):
    found[rel].setdefault(hashlib.md5(data).hexdigest(), (source, data))


for folder in sorted((WORK / "downloaded").glob("[0-9][0-9][0-9]")):
    for p in sorted(folder.rglob("*")):
        low = str(p.relative_to(folder)).lower().replace("/", "\\")
        if p.suffix.lower() == ".nif":
            if "meshes\\" in low:
                rel = low.split("meshes\\", 1)[1]
            else:
                rel = next((w for w in want if low.endswith(w)), None)
            if rel in want:
                add(rel, p.read_bytes(), folder.name + ":" + low)
        elif p.suffix.lower() == ".ba2":
            try:
                for name, f, off, packed, size in entries(str(p)):
                    n = name.lower().replace("/", "\\")
                    if n.startswith("meshes\\") and n[7:] in want:
                        f.seek(off)
                        d = f.read(packed or size)
                        add(n[7:], zlib.decompress(d) if packed else d, folder.name + ":" + p.name)
            except Exception as e:
                print("ba2", p.name, e)
out = {}
for rel in sorted(want):
    copies = found.get(rel)
    if not copies:
        out[rel] = {"absent": True}
        continue
    md5, (source, data) = list(copies.items())[-1]
    try:
        out[rel] = {**sides(data), "md5": md5, "source": source, "versions": len(copies)}
    except Exception as e:
        out[rel] = {"error": repr(e), "source": source}
    target = WORK / "mod-originals" / relative(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
json.dump(out, open(WORK / "modsthird.json", "w"), indent=1)
print("wanted", len(want), "read", sum("left" in v for v in out.values()), "absent", sum("absent" in v for v in out.values()))
