"""How far each sleeve of the mod outfits reaches, from the unpacked downloads. Writes mods.json."""
import collections, hashlib, json, re, struct, zlib
from pathlib import Path
from lib import *

wanted = json.load(open(WORK / "wanted.json"))
found = collections.defaultdict(dict)          # relative path -> {md5: (source, bytes getter)}


def add(rel, data, source):
    found[rel].setdefault(hashlib.md5(data).hexdigest(), (source, data))


want = set(wanted)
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
json.dump(out, open(WORK / "mods.json", "w"), indent=1)
ok = [v for v in out.values() if "left" in v]
short = [p for p, v in out.items() if "left" in v and v["left"] > 15 and v["right"] > 33 and v["right"] - v["left"] > 3]
print("wanted", len(want), "read", len(ok), "absent", sum("absent" in v for v in out.values()), "errors", sum("error" in v for v in out.values()), "short", len(short), "several versions", sum(v.get("versions", 0) > 1 for v in ok))
for p in short:
    print(out[p]["left"], out[p]["right"], p, "|", wanted[p][0], out[p]["shapes"][:4])
