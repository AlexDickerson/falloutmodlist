"""What can be seen from inside an area, going by the shape of the land alone.

python sightlines.py <folder with land.bin.gz and fmap.json.gz> <Areas.txt> <area name> [place ...]

For each place: from which share of the area its ground could be seen, and things 20, 60 and 120 meters high there. Buildings and
trees also hide things, so the truth is lower. The two files hold heights and map markers read from Fallout4.esm. They are derived
from the game, so they aren't in this repository."""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

EYE, METER, CELL, LEFT, BOTTOM = 125, 70, 4096, -34, -37       # the first cell of the data


def heights(folder):
    kind = np.dtype([("x", "<i4"), ("y", "<i4"), ("h", "<f4", (1089,))])
    land = np.zeros((64 * 32 + 1, 64 * 32 + 1), np.float32)
    for cell in np.frombuffer(gzip.open(folder / "land.bin.gz").read(), kind):
        i, j = (int(cell["x"]) - LEFT) * 32, (int(cell["y"]) - BOTTOM) * 32
        land[j:j + 33, i:i + 33] = cell["h"].reshape(33, 33)
    return land


def height(land, x, y):
    i = np.clip((np.asarray(x, float) - LEFT * CELL) / 128, 0, 2047.99)
    j = np.clip((np.asarray(y, float) - BOTTOM * CELL) / 128, 0, 2047.99)
    a, b, i, j = i % 1, j % 1, i.astype(int), j.astype(int)
    return (land[j, i] * (1 - a) + land[j, i + 1] * a) * (1 - b) + (land[j + 1, i] * (1 - a) + land[j + 1, i + 1] * a) * b


def outline(file, name):
    points, here = [], False
    for line in file.read_text(encoding="utf-8").splitlines():
        key, _, rest = line.strip().partition(" ")
        if key == "area":
            here = rest.strip() == name
        elif key == "outline" and here:
            numbers = [float(n) for n in rest.split()]
            points += zip(numbers[::2], numbers[1::2])
    if not points:
        sys.exit(f"there is no area {name}")
    return points


def spots(points, step=384):
    xs, ys = zip(*points)
    x, y = np.meshgrid(np.arange(min(xs), max(xs), step), np.arange(min(ys), max(ys), step))
    inside = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        if y1 != y2:
            inside ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return x[inside], y[inside]


def hidden(land, x, y, tx, ty):
    """How high something at tx, ty has to be to be seen from each x, y."""
    far = np.hypot(tx - x, ty - y)
    t = np.linspace(0.002, 0.985, 1200)[:, None]
    eye = height(land, x, y) + EYE
    slope = ((height(land, x + t * (tx - x), y + t * (ty - y)) - eye) / (t * far)).max(0)
    return eye + slope * far - height(land, tx, ty), far


def main():
    folder, areas, name, *places = sys.argv[1:]
    land = heights(Path(folder))
    markers = {m[4]: m[2:4] for m in json.load(gzip.open(Path(folder) / "fmap.json.gz"))["mark"] if m[4] and m[8] == 60}
    x, y = spots(outline(Path(areas), name))
    print(f"{'from ' + name:32} distance  ground   20 m   60 m  120 m")
    for place in places or sorted(markers):
        need, far = hidden(land, x, y, *markers[place])
        shares = "".join(f"{(need < high * METER).mean() * 100:6.0f}%" for high in (0, 20, 60, 120))
        print(f"{place:32} {far.mean() / METER:6.0f} m {shares}")


if __name__ == "__main__":
    main()
