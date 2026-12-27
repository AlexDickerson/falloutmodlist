"""Can you look through a scope model? For each model, looks along the barrel axis for an opening that goes all the way through.

    python -B bore.py --models <models.zip> [<models.zip> ...] --list models.json --out bore.json [--jobs 4]

Read-only. "open" = a hole through everything solid. "capped" = a hole once flat pieces (lenses) are taken out.
"solid" = no hole. Sizes in game units, 1 unit = 1.43 cm.
"""
import argparse
import json
import multiprocessing
import re

import numpy as np

import assemble

CELL = .06
MARK = re.compile(r"reticle|\bret\b|dot|cross|chevron|horseshoe|holo", re.I)


def cover(points, faces, low, shape):
    """Which cells of the view along Y the triangles cover."""
    grid = np.zeros(shape, bool)
    flat = (points[:, [0, 2]] - low) / CELL
    for tri in flat[faces]:
        a, b = np.floor(tri.min(0)).astype(int), np.ceil(tri.max(0)).astype(int)
        a, b = np.maximum(a, 0), np.minimum(b + 1, shape)
        if (b <= a).any():
            continue
        x, z = np.meshgrid(np.arange(a[0], b[0]) + .5, np.arange(a[1], b[1]) + .5, indexing="ij")
        (x0, z0), (x1, z1), (x2, z2) = tri
        area = (x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)
        if abs(area) < 1e-9:
            continue
        u = ((x1 - x) * (z2 - z) - (x2 - x) * (z1 - z)) / area
        v = ((x2 - x) * (z0 - z) - (x0 - x) * (z2 - z)) / area
        grid[a[0]:b[0], a[1]:b[1]] |= (u >= -.01) & (v >= -.01) & (u + v <= 1.01)
    return grid


def hole(solid):
    """(radius, cell) of the largest round opening that is closed all around."""
    free = ~solid
    out = np.zeros_like(free)
    out[0], out[-1], out[:, 0], out[:, -1] = free[0], free[-1], free[:, 0], free[:, -1]
    while True:
        n = out.copy()
        n[1:] |= out[:-1]; n[:-1] |= out[1:]; n[:, 1:] |= out[:, :-1]; n[:, :-1] |= out[:, 1:]
        n &= free
        if (n == out).all():
            break
        out = n
    left, r, at = free & ~out, 0, None
    while left.any():
        r += 1
        at = tuple(np.argwhere(left)[len(np.argwhere(left)) // 2])
        n = left.copy()
        n[1:] &= left[:-1]; n[:-1] &= left[1:]; n[:, 1:] &= left[:, :-1]; n[:, :-1] &= left[:, 1:]
        left = n
    return r * CELL, at


def look(models, name):
    got = models("meshes/" + name if not name.startswith("meshes/") else name)
    if not got:
        return dict(model=name, state="missing")
    shapes = [s for s in got[0] if len(s[2])]
    solid = [s for s in shapes if not s[3]]
    effect = [s for s in shapes if s[3]]
    if not solid:
        return dict(model=name, state="nothing solid", effects=[[s[0], s[4]] for s in effect])
    every = np.concatenate([s[1] for s in solid])
    low, high = every[:, [0, 2]].min(0) - 3 * CELL, every[:, [0, 2]].max(0) + 3 * CELL
    size = np.minimum(np.ceil((high - low) / CELL).astype(int) + 1, 1500)
    grids = [cover(s[1], s[2], low, size) for s in solid]
    r, at = hole(np.any(grids, 0))
    thin = [np.ptp(s[1][:, 1]) < .6 or bool(re.search(r"lens|glass", s[0] + s[4], re.I)) for s in solid]
    r2, at2 = hole(np.any([g for g, t in zip(grids, thin) if not t] or [np.zeros(size, bool)], 0))
    state, use, spot = ("open", r, at) if r >= .3 else ("capped", r2, at2) if r2 >= .3 else ("solid", max(r, r2), at2 or at)
    caps = [[s[0], s[4]] for s, g, t in zip(solid, grids, thin) if t and spot and g[spot]] if state == "capped" else []
    where = low + (np.array(spot) + .5) * CELL if spot else None
    inside = []
    for s in effect:
        mid = (s[1].min(0) + s[1].max(0))[[0, 2]] / 2
        if where is not None and np.abs(mid - where).max() < max(use, .5):
            inside.append([s[0], s[4]])
    return dict(model=name, state=state, radius=round(float(use), 2), at=[round(float(v), 2) for v in where] if where is not None else None,
                length=round(float(np.ptp(every[:, 1])), 1), caps=caps, effects=inside,
                reticle=any(MARK.search(a + " " + b) for a, b in inside), shapes=len(solid))


def start(paths):
    global MODELS
    MODELS = assemble.Models(*paths)


def one(name):
    try:
        return look(MODELS, name)
    except Exception as error:
        return dict(model=name, state="failed", error=repr(error))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--list", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    with multiprocessing.Pool(a.jobs, start, (a.models,)) as pool:
        out = pool.map(one, json.load(open(a.list)), chunksize=4)
    json.dump(out, open(a.out, "w"), separators=(",", ":"))
    count = {}
    for r in out:
        count[r["state"]] = count.get(r["state"], 0) + 1
    print(len(out), "models", count, sum(bool(r.get("reticle")) for r in out), "with a reticle")
