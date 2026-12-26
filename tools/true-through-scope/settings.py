"""Writes True Through Scope settings files from a list of scopes.

    python -B settings.py --models <models.zip> [...] --list trials.json --out <WeaponConfigs folder>

The lens place in the list is in the scope model's own space. The gun is put together from its parts to find
where that is on the gun. "camera" moves the eye while aiming (right, forward, up in game units).
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "see-through-scopes"))
import assemble


def mount(models, base, parts, scope):
    """The scope model's (turn, place, scale) on the gun, or None."""
    names = [p for p in [base] + parts if p != scope]
    points = {}
    waiting = [models(n) for n in names]
    lost = [n for n, m in zip(names, waiting) if m is None]
    if lost or models(scope) is None:
        raise SystemExit("Not in the model files: " + ", ".join(lost or [scope]))
    first = True
    while waiting:
        rest = []
        for m in waiting:
            at = assemble.EYE if first else next((points["p-" + c.lower()[2:]] for c in m[2] if "p-" + c.lower()[2:] in points), None)
            first = False
            if at is None:
                rest.append(m)
                continue
            for bone, name, own in m[1]:
                points.setdefault(name.lower(), assemble.join(at, assemble.join(m[3].get(bone, assemble.EYE), own)))
        if len(rest) == len(waiting):
            break
        waiting = rest
    return next((points["p-" + c.lower()[2:]] for c in models(scope)[2] if "p-" + c.lower()[2:] in points), None)


def angles(turn):
    """Degrees around X, Y and Z, for a turn made of X, then Y, then Z (R = Rx Ry Rz, vectors as columns)."""
    y = np.arcsin(np.clip(turn[0, 2], -1, 1))
    return [float(np.degrees(a)) for a in (np.arctan2(-turn[1, 2], turn[2, 2]), y, np.arctan2(-turn[0, 1], turn[0, 0]))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--list", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    models = assemble.Models(*a.models)
    os.makedirs(a.out, exist_ok=True)
    for t in json.load(open(a.list, encoding="utf-8")):
        at = mount(models, t["base"], t["models"], t["scope"])
        if at is None:
            raise SystemExit(t["name"] + ": the scope finds no place on the gun")
        turn, place, size = at
        center = place + size * turn @ np.array(t["lens"]["center"], float)
        low, high, start = t["zoom"]
        form = lambda f: {"localFormID": f[0].zfill(8), "modFileName": f[1]}
        out = {
            "weapon": form(t["part"]),
            "match": {"weapon": form(t["gun"]), "requiredMods": []},
            "camera": {"deltaPosX": round(float(center[0]), 4), "deltaPosY": round(float(center[1]), 4),
                       "deltaPosZ": round(float(center[2]), 4), "deltaRot": [round(x, 3) + 0.0 for x in angles(turn)],
                       "deltaScale": round(float(size * t["lens"]["radius"]), 4)},
            "scopeSettings": {"minMagnification": low, "maxMagnification": high, "initialMagnification": start,
                              "nightVision": False, "thermalVision": False},
            "reticle": {"customPath": t["reticle"], "scale": 1.0, "offsetX": 0.0, "offsetY": 0.0, "scaleWithZoom": False},
            "zoomData": {"fovMult": 1.1, "offsetX": t["camera"][0], "offsetY": t["camera"][1], "offsetZ": t["camera"][2]},
            "modelName": "IronManLens.nif",
        }
        file = "_".join([t["part"][1], t["part"][0].zfill(8), t["gun"][1], t["gun"][0].zfill(8)]).replace(".", "_").replace(" ", "_") + ".json"
        with open(os.path.join(a.out, file), "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2)
        print(t["name"], file, out["camera"])


if __name__ == "__main__":
    main()
