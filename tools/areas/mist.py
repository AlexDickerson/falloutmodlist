"""Lays the game's own ground mist along the outline of Sanctuary: python mist.py <folder with land.bin.gz> > sanctuary-mist.txt
Form, position, rotation and scale of each cloud. They lie just outside the line, so the player meets the mist before the edge."""
import math
import re
import sys
from pathlib import Path

from sightlines import height, heights
import numpy as np

MIST, SCALE = "02B784", 2.2                 # MistGroundSlow01, about 890 x 850 and 216 high
STEP, OUTSIDE = 1000, 500
WATER = 7230                                # the river in the south

text = (Path(__file__).parents[2] / "f4se/plugins/areas/data/Areas/F4SE/Plugins/Areas.txt").read_text()
block = re.search(r"^area Sanctuary$(.*?)^area ", text, re.M | re.S)[1]
n = [float(v) for line in re.findall(r"^outline (.*)", block, re.M) for v in line.split()]
line = list(zip(n[::2], n[1::2]))
land = heights(Path(sys.argv[1]))
middle = [sum(c) / len(line) for c in zip(*line)]
count = 0
for (x1, y1), (x2, y2) in zip(line, line[1:] + line[:1]):
    long = math.hypot(x2 - x1, y2 - y1)
    out = ((y2 - y1) / long, (x1 - x2) / long)
    if out[0] * (x1 - middle[0]) + out[1] * (y1 - middle[1]) < 0:
        out = -out[0], -out[1]
    parts = max(1, round(long / STEP))
    for i in range(parts):
        t = (i + 0.5) / parts
        x, y = x1 + (x2 - x1) * t + out[0] * OUTSIDE, y1 + (y2 - y1) * t + out[1] * OUTSIDE
        z = max(float(height(land, np.array([[x]]), np.array([[y]]))[0, 0]), WATER)
        print(f"{MIST} {x:.2f} {y:.2f} {z:.2f} 0.00 0.00 {count * 137 % 360:.2f} {SCALE}")
        count += 1
