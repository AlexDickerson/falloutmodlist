"""Lays a collapsed highway along the north edge of Lexington, from pieces of the base game.

python cover.py <folder with land.bin.gz and fmap.json.gz> <layout file to write>

Each line of the layout: base form, x, y, z, x angle, y angle, z angle (degrees, as in the Creation Kit). tools/areas/cover.pas makes
the plugin from it. The pieces stand outside the outline, so nobody walks there and no navmesh changes."""
import math
import sys
from pathlib import Path

import numpy as np

from sightlines import EYE, METER, height, heights, outline, spots

EDGE = (-43000, 46000), (-32000, 48000), (-22000, 43000)        # the north side of the outline in Areas.txt
AREAS = Path(__file__).parents[2] / "f4se/plugins/areas/data/Areas/F4SE/Plugins/Areas.txt"
# form, and the box around it: x is along the road, y across, z up
DECK = 0x051EA1, (-1024, -792, -618, 1024, 792, 137)
END = 0x074858, (-1823, -817, -692, 0, 816, 136)
COLUMN = 0x051EB4, (-231, -231, -165, 231, 231, 1993)
CHUNKS = (0x06F999, (-1479, -792, -128, 1443, 792, 138)), (0x06F99B, (-967, -796, -239, 930, 790, 185)), (0x060E3F, (-870, -589, -201, 1085, 598, 272))
SMALL = (0x064136, (-405, -412, -183, 431, 397, 9)), (0x064139, (-286, -338, -117, 299, 319, 33)), (0x064135, (-659, -485, -80, 691, 306, 80))
# Piece, how far along the edge, how far outside it, then in degrees: turn against the edge, lift of the far end, lean toward the town.
# A power pylon stands at 8800, 930 outside, and an old house at 16500.
PIECES = [
    (END, 1500, 1250, 4, 0, 24), (DECK, 2450, 1200, -5, 5, 30), (DECK, 4350, 1150, 6, -4, 38), (CHUNKS[0], 5900, 1000, 14, 6, 28),
    (DECK, 7200, 1150, -4, 3, 34), (CHUNKS[1], 8650, 1500, 25, 0, 40), (DECK, 10050, 1200, 7, -6, 27), (DECK, 11700, 1150, -8, 4, 36),
    (DECK, 13500, 1150, 3, 7, 31), (CHUNKS[2], 14900, 1000, -20, 0, 35), (DECK, 16300, 1450, -3, -5, 33), (DECK, 18150, 1200, 6, 4, 29),
    (CHUNKS[0], 19700, 1100, -12, -7, 34),
    (COLUMN, 3400, 1900, 0, 0, 0), (COLUMN, 6300, 1900, 0, 4, -7), (COLUMN, 12600, 1950, 0, 0, 0), (COLUMN, 15400, 1900, 30, -5, 6), (COLUMN, 18900, 1950, 0, 0, 0),
    (SMALL[0], 3350, 420, 40, 8, 10), (SMALL[1], 5500, 380, 75, 0, 12), (SMALL[2], 6350, 450, 10, 6, 8), (SMALL[1], 8300, 520, 200, 10, 0),
    (SMALL[0], 9100, 700, 130, 0, 15), (SMALL[2], 10900, 430, 60, -8, 10), (SMALL[1], 12600, 400, 20, 5, 5), (SMALL[0], 14300, 420, 300, 10, 12),
    (SMALL[2], 15600, 520, 95, 0, 14), (SMALL[1], 17300, 480, 160, 6, 0), (SMALL[0], 19100, 420, 15, 0, 10)]
BURIED = 110


def turn(axis, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


def angles(m):
    """The game turns clockwise, first around z, then around the world's y and x."""
    a = math.atan2(-m[1, 2], m[2, 2]), math.asin(max(-1, min(1, m[0, 2]))), math.atan2(-m[0, 1], m[0, 0])
    return [math.degrees(-v) % 360 for v in a]


def along(t, out):
    for (ax, ay), (bx, by) in zip(EDGE, EDGE[1:]):
        length = math.hypot(bx - ax, by - ay)
        if t <= length or (bx, by) == EDGE[-1]:
            ux, uy = (bx - ax) / length, (by - ay) / length
            return ax + ux * t - uy * out, ay + uy * t + ux * out, math.degrees(math.atan2(uy, ux))
        t -= length


def place(land):
    layout, corners = [], []
    for (form, box), t, out, yaw, lift, lean in PIECES:
        x, y, edge = along(t, out)
        m = turn("z", edge + yaw) @ turn("y", -lift) @ turn("x", lean)
        points = np.array([[i, j, k] for i in (box[0], (box[0] + box[3]) / 2, box[3]) for j in (box[1], box[4]) for k in (box[2], box[5])]) @ m.T
        ground = height(land, points[:, 0] + x, points[:, 1] + y)
        # So deep that both ends reach the ground, but the piece still rests on its lowest corner.
        z = float((ground - points[:, 2]).max()) - BURIED
        ends = [float((points[side, 2] + z - ground[side]).min()) for side in (slice(0, 4), slice(8, 12))]
        z -= max(0.0, max(ends) - 20)
        layout.append((form, x, y, z, *angles(m)))
        corners.append(points + (x, y, z))
    return layout, corners


def seen(land, corners):
    """Share of the directions to the north in which land more than 300 m past the edge shows, without and with the highway."""
    x, y = spots(outline(AREAS, "Lexington"), 768)
    eye = height(land, x, y) + EYE
    far = np.arange(200, 50000, 200.0)
    results = []
    for heading in range(-50, 61, 5):
        dx, dy = math.sin(math.radians(heading)), math.cos(math.radians(heading))
        slope = (height(land, x[:, None] + far * dx, y[:, None] + far * dy) - eye[:, None]) / far
        bare = slope >= np.maximum.accumulate(slope, 1) - 1e-9
        wall = np.full(slope.shape, -9.0)
        cross = np.zeros(len(x))
        for (ax, ay), (bx, by) in zip(EDGE, EDGE[1:]):
            det = dx * (ay - by) - dy * (ax - bx)
            d = ((ax - x) * (ay - by) - (ay - y) * (ax - bx)) / det
            s = (dx * (ay - y) - dy * (ax - x)) / det
            cross = np.where((s >= 0) & (s <= 1) & (d > 0), d, cross)
        for c in corners:
            # Seen from here the piece covers the directions between its outer corners, up to about its middle height at the top.
            top = np.sort(c[:, 2])[-6:].mean()
            cx, cy = c[:, 0] - x[:, None], c[:, 1] - y[:, None]
            side, ahead = cx * dy - cy * dx, cx * dx + cy * dy
            hit = (side.min(1) < 0) & (side.max(1) > 0) & (ahead.min(1) > 0)
            d = ahead.mean(1)
            wall = np.where((hit[:, None]) & (far > d[:, None]), np.maximum(wall, ((top - eye) / np.maximum(d, 1))[:, None]), wall)
        beyond = far > (cross + 300 * METER)[:, None]
        use = cross > 0
        results.append([(bare & beyond).any(1)[use], (bare & beyond & (slope > wall)).any(1)[use]])
    return [float(np.concatenate([r[i] for r in results]).mean()) for i in (0, 1)]


def main():
    land = heights(Path(sys.argv[1]))
    layout, corners = place(land)
    Path(sys.argv[2]).write_text("".join(f"{form:06X} " + " ".join(f"{v:.2f}" for v in rest) + "\n" for form, *rest in layout), encoding="ascii")
    for (form, x, y, z, *_), c in zip(layout, corners):
        print(f"{form:06X} at {x:.0f} {y:.0f} {z:.0f}, {(c[:, 2].max() - height(land, x, y)) / METER:.0f} m above the ground")
    bare, covered = seen(land, corners)
    print(f"land far past the north edge shows in {bare:.0%} of the directions without it, {covered:.0%} with it (land only, no trees)")


if __name__ == "__main__":
    main()
