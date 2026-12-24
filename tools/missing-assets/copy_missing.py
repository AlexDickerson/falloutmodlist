"""Build a small mod of existing files copied to the paths other mods expect them at.

Reads the list in copies.tsv and writes only into --out. Skips a path that a loaded mod already provides.
"""
import argparse
import hashlib
import os

import esp
import files

ap = argparse.ArgumentParser()
ap.add_argument("--mo2", required=True)
ap.add_argument("--data", required=True)
ap.add_argument("--profile", default="Simple Ammo Switch")
ap.add_argument("--out", required=True)
ap.add_argument("--list", default="copies.tsv", help="list to copy from, in this folder")
a = ap.parse_args()

here = os.path.dirname(os.path.abspath(__file__))
plugins, _ = esp.load_order(a.mo2, a.data, a.profile)
data = files.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
for line in open(os.path.join(here, a.list), encoding="utf-8"):
    if line.startswith("#") or not line.strip():
        continue
    dest, source, _ = line.rstrip("\n").split("\t")
    if dest in data.index:
        print("SKIP, already there:", dest)
        continue
    if source not in data.index:
        print("NO SOURCE:", source)
        continue
    body = data.read(source)
    path = os.path.join(a.out, *dest.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)
    note = ""
    if dest.endswith(".nif"):
        mats, texs, _ = files.nif_refs(body)
        wants = [files.norm(m, "materials") for m in mats] + [files.norm(t, "textures") for _, t in texs]
        missing = [w for w in wants if w not in data.index]
        note = f"  refers to missing files: {missing}" if missing else ""
    print(hashlib.md5(body).hexdigest(), len(body), dest, "<-", data.index[source][0], note)
