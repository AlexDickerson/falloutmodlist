"""Which downloaded archive holds each of the wanted plugins. Listing only, nothing is unpacked."""
import json, subprocess, collections, os
from pathlib import Path
here = Path(os.environ.get("SLEEVES_WORK", ".")).resolve()
downloads = Path(os.environ["SLEEVES_DOWNLOADS"])
wanted = {x for ps in json.load(open(here / "wanted.json")).values() for x in ps[:1]} - {"ironmanoutfits.esp"}
found = collections.defaultdict(list)
for a in sorted(downloads.iterdir()):
    if a.suffix.lower() not in (".zip", ".7z", ".rar"):
        continue
    out = subprocess.run(["7z", "l", "-slt", str(a)], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    names = [line[7:] for line in out.splitlines() if line.startswith("Path = ")][1:]
    for n in names:
        base = n.replace("/", "\\").rsplit("\\", 1)[-1].lower()
        if base in wanted:
            found[base].append({"archive": a.name, "files": [f for f in names if f.lower().endswith((".ba2", ".nif"))]})
json.dump(found, open(here / "archives.json", "w"), indent=1)
print("found", len(found), "of", len(wanted))
print("missing", sorted(wanted - set(found)))
