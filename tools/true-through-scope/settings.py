"""Writes True Through Scope settings files from a list of scopes.

    python -B settings.py --models <models.zip> [...] --list trials.json --out <WeaponConfigs folder>

The lens place in the list is in the scope model's own space. The gun is put together from its parts to find
where that is on the gun. "camera" moves the eye while aiming (right, forward, up in game units).

    python -B settings.py --places scopes.json --out <WeaponConfigs folder>

scopes.json holds calculated places on the gun, one entry for each gun and scope, so it needs no models.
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


def write(folder, part, gun, center, turn, radius, zoom, reticle, camera):
    form = lambda f: {"localFormID": f[0].zfill(8), "modFileName": f[1]}
    low, high, start = zoom
    out = {
        "weapon": form(part),
        "match": {"weapon": form(gun), "requiredMods": []},
        "camera": {"deltaPosX": round(float(center[0]), 4), "deltaPosY": round(float(center[1]), 4),
                   "deltaPosZ": round(float(center[2]), 4), "deltaRot": [round(x, 3) + 0.0 for x in angles(np.array(turn))],
                   "deltaScale": round(float(radius), 4)},
        "scopeSettings": {"minMagnification": low, "maxMagnification": high, "initialMagnification": start,
                          "nightVision": False, "thermalVision": False},
        "reticle": {"customPath": reticle, "scale": 1.0, "offsetX": 0.0, "offsetY": 0.0, "scaleWithZoom": False},
        "zoomData": {"fovMult": 1.0, "offsetX": camera[0], "offsetY": camera[1], "offsetZ": camera[2]},
        "modelName": "IronManLens.nif",
    }
    file = "_".join([part[1], part[0].zfill(8), gun[1], gun[0].zfill(8)]).replace(".", "_").replace(" ", "_") + ".json"
    path = os.path.join(folder, file)
    if os.path.exists(path):
        raise SystemExit(file + " exists already")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return file, out["camera"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+")
    ap.add_argument("--list")
    ap.add_argument("--places")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if bool(a.places) == bool(a.models and a.list):
        ap.error("give either --places, or --models and --list")
    os.makedirs(a.out, exist_ok=True)
    if a.places:
        rows = json.load(open(a.places, encoding="utf-8"))
        for t in rows:
            # One size on screen for every lens: the eye is max(3, 2.86 radii) behind it, so a small lens grows to match.
            write(a.out, t["part"], t["gun"], t["lens"], t["turn"], max(t["radius"], 3 / 2.86), [t["zoom"]] * 3, "IronMan\\Mil.dds", t["camera"])
        print(len(rows), "settings files")
        return
    models = assemble.Models(*a.models)
    for t in json.load(open(a.list, encoding="utf-8")):
        at = mount(models, t["base"], t["models"], t["scope"])
        if at is None:
            raise SystemExit(t["name"] + ": the scope finds no place on the gun")
        turn, place, size = at
        center = place + size * turn @ np.array(t["lens"]["center"], float)
        print(t["name"], *write(a.out, t["part"], t["gun"], center, turn, size * t["lens"]["radius"], t["zoom"], t["reticle"], t["camera"]))


if __name__ == "__main__":
    main()
