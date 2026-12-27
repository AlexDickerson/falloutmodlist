"""Writes recipe.json from the models the profile loads: which triangles are the handguard.

The recipe holds only names, numbers and checksums. Run once per version of the gun mod or of Shared Parts.
Pieces are a shape's connected pieces, numbered largest first (ties: lowest triangle first)."""
import hashlib
import json
import os

import build
import common

HERE = os.path.dirname(os.path.abspath(__file__))
M4 = "meshes/warfightersworkshop/mwiim4/"
GUARD = "meshes/ironman/shared/guards/mwiim4/"
# key, model, and for each shape of it (in file order) the pieces that are NOT handguard; "all" keeps the whole shape out.
# A "barrel" is split in two; a "guard" (another gun's handguard on an M4 barrel) keeps only its handguard.
CUTS = [
    ("standard", "barrel", M4 + "barrel.nif", [{1, 6, 7, 8, 9, 10}]),
    ("shroud", "barrel", M4 + "barrels/barhvy.nif", [{1, 2, 6, 7, 9, 10, 11, 12, 13}]),
    ("short", "barrel", M4 + "barrels/barshort.nif", [{1, 2, 7, 8, 9}]),
    ("trench", "barrel", M4 + "barrels/barlight.nif", [{1, 4, 9, 10, 11, 12} | set(range(25, 33))]),
    ("long", "barrel", M4 + "barrels/barlong.nif", [{1, 2, 7, 8, 9, 10}]),
    ("hightower", "barrel", M4 + "barrels/m16barrel.nif", [set(), set(), {6, 10}, "all", set(), {3, 6, 7}, {2, 13}, set(), "all"]),
    ("th4", "barrel", M4 + "barrels/barmidhvy.nif", [set(), set(), set(), set(), {2, 4, 5}]),
    ("torque", "barrel", M4 + "barrels/barhvyshort.nif", [{1, 2, 6, 7, 9, 10, 11, 12, 13}]),
    ("ftac", "barrel", M4 + "barrels/barrelftac.nif", [{1, 3, 4}]),
    ("bull", "barrel", M4 + "barrels/barbull.nif", ["all", set()]),
    ("ddm4", "guard", GUARD + "mk18_mk18_barrel_long_blockii.nif", [{4, 5, 12}]),
    ("mlok15", "guard", GUARD + "mk18_mk18_barrel_long.nif", [set(), "all", set(), set()]),
    ("noveske", "guard", GUARD + "ru556_ru556_barrel_noveske.nif", [set(), set(), "all", "all"]),
    ("sr556", "guard", GUARD + "ru556_ru556_barrel_long.nif", [set(), "all", "all"]),
    ("skeleton", "guard", GUARD + "mw1mike4_barrelskel.nif", [{1, 3, 8}, set()]),
    ("taclite", "guard", GUARD + "mw1mike4_taclight.nif", ["all", set()]),
]
# what rides on the handguard: its rails, the iron front sight, and where shared grips and rail devices mount
POINTS = ["P-ModRailLeft", "P-ModRailRight", "P-ModRailUpper", "P-ModRailLower", "P-FrontSight",
          "P-IM_FgV", "P-IM_FgA", "P-IM_DevR"]
OUT = "meshes/IronManHandguards/"


def ranges(ids):
    out = []
    for t in ids:
        if out and out[-1][1] == t - 1:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def main():
    cuts = []
    for key, kind, model, stay in CUTS:
        path, mod = common.loose(model)
        data = open(path, "rb").read()
        nif = build.Nif(data)
        at = build.shapes(nif)
        assert len(at) == len(stay), (key, len(at), len(stay))
        shapes, taken, total = [], 0, 0
        for i, out_of in zip(at, stay):
            pieces = build.pieces(nif, i)
            guard = [] if out_of == "all" else sorted(t for n, p in enumerate(pieces) if n not in out_of for t in p)
            shapes.append(dict(name=nif.name(i), triangles=build.layout(nif, i)[3], handguard=ranges(guard)))
            taken, total = taken + len(guard), total + shapes[-1]["triangles"]
        out = dict(handguard=f"{OUT}mwiim4_handguard_{key}.nif")
        if kind == "barrel":
            out["barrel"] = f"{OUT}mwiim4_barrel_{key}.nif"
        cuts.append(dict(name=key, kind=kind, source=dict(mod=mod, file=model, sha256=hashlib.sha256(data).hexdigest()),
                         shapes=shapes, out=out))
        print(key, taken, "of", total, "triangles to the handguard, from", mod)
    with open(os.path.join(HERE, "recipe.json"), "w", newline="\n") as f:
        json.dump(dict(socket="IM_Handguard", handguard_points=POINTS, cuts=cuts), f, indent=1)


if __name__ == "__main__":
    main()
