"""Which handguard fits which barrel. fit.json is the list to edit: a pair listed there does not fit.
Nothing in the game enforces it (the workbench ignores keyword rules); the gun bench page hides these pairs.

    python -B fit.py --out <mod folder>          writes the gun bench file from fit.json, measuring first if there is none
    python -B fit.py --out <mod folder> --redo   measures afresh, dropping hand edits"""
import argparse
import json
import os

import numpy as np

import build
import make_plugin as mp

HERE = build.HERE
PATH = os.path.join(HERE, "fit.json")
# barrels whose iron front sight is the fixed triangular block; its place comes from the fitted handguard
FIXED_SIGHT = {"shroud", "torque", "hightower"}


def measure(out):
    """per cut: how far forward each side reaches, and where it puts the front sight"""
    m = {}
    for cut in build.recipe()["cuts"]:
        end = {}
        for side, path in cut["out"].items():
            nif = build.Nif(open(os.path.join(out, *path.split("/")), "rb").read())
            pts = []
            for i in build.shapes(nif):
                if build.hidden(nif, i):
                    continue
                p = build.positions(build.arrays(nif, i)[0])
                # the shared meshes place their shapes with a node above them
                p = place(nif, i, p)
                pts.append(p)
            end[side] = float(np.concatenate(pts)[:, 1].max())
            if side == "handguard":
                sight, = [q for q in nif.parents() if q[1] == "P-FrontSight"]
                end["sight"] = float(sight[3][1])
        if cut["kind"] == "barrel":
            data = build.source(cut)
            whole = build.Nif(data)
            sight, = [q for q in whole.parents() if q[1] == "P-FrontSight"]
            end["own_sight"] = float(sight[3][1])
        m[cut["name"]] = end
    return m


def place(nif, i, points):
    """shape points in gun space: through the shape's own transform and every node above it"""
    import struct
    chain, at = [i], i
    while True:
        above = [j for j, (kind, d) in enumerate(nif.blk) if kind == "NiNode" and at in children(nif, j)]
        if not above:
            break
        at = above[0]
        chain.append(at)
    for j in chain:
        o = nif.av(j) + 4
        d = nif.blk[j][1]
        t = np.array(struct.unpack_from("<3f", d, o))
        r = np.array(struct.unpack_from("<9f", d, o + 12)).reshape(3, 3)
        scale, = struct.unpack_from("<f", d, o + 48)
        points = points @ (r * scale).T + t
    return points


def children(nif, j):
    import struct
    d = nif.blk[j][1]
    at = nif.av(j) + 4 + 52 + 4          # flags, translation, rotation, scale, collision
    n, = struct.unpack_from("<I", d, at)
    return struct.unpack_from("<%di" % n, d, at + 4)


def blocks(m):
    barrels = [k for k in m if "barrel" in m[k]]
    out = []
    for b in barrels:
        for h in m:
            why = None
            if m[h]["handguard"] > m[b]["barrel"] - 0.5:
                why = "the handguard reaches the muzzle"
            elif b in FIXED_SIGHT and abs(m[h]["sight"] - m[b]["own_sight"]) > 0.5:
                why = "the fixed front sight would leave the gas block"
            if why:
                out.append(dict(barrel=b, handguard=h, why=why))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    if a.redo or not os.path.exists(PATH):
        found = blocks(measure(a.out))
        with open(PATH, "w", newline="\n") as f:
            f.write('{"blocked": [\n' + ",\n".join(" " + json.dumps(x) for x in found) + "\n]}\n")
    blocked = json.load(open(PATH))["blocked"]

    ref = lambda plugin, number: f"{plugin}|0x{number:06X}"
    barrels = {k: ref("MWIIM4.esp", n) for k, n, _ in mp.CUT}
    guards = {k: ref(mp.PLUGIN, mp.GUARD_ID + i) for i, (k, _, _) in enumerate(mp.CUT)}
    guards.update({k: ref("IronManSharedFurniture.esp", n) for k, n, _ in mp.MOVED})
    pairs = [[barrels[x["barrel"]], guards[x["handguard"]]] for x in blocked]
    path = os.path.join(a.out, "F4SE", "Plugins", "FieldInventory", "fit", "mwiim4.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write('{"misfits": [\n' + ",\n".join(" " + json.dumps(p) for p in pairs) + "\n]}\n")

    gone = {(x["barrel"], x["handguard"]) for x in blocked}
    print(len(pairs), "pairs of", len(barrels) * len(guards), "->", path)
    for b in barrels:
        print(b.ljust(10), "fits", [h for h in guards if (b, h) not in gone])
    print("barrels that do not fit the standard handguard:", [b for b in barrels if (b, "standard") in gone])


if __name__ == "__main__":
    main()
