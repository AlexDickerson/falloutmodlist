"""Lays a collapsed highway with wrecks along the north edge of Lexington, from pieces of the base game.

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
# A power pylon stands at 8800, 930 outside, and an old house at 16500. Between 9800 and 12800 trees and a bank already close the view,
# so only rubble lies there. No two neighbors lean alike: some dropped flat, some lie on their side, one points at the sky.
PIECES = [
    (END, 1500, 1350, 9, 0, 16), (DECK, 2700, 1500, -14, 9, 41), (DECK, 4500, 1250, 11, -3, 6), (CHUNKS[0], 5850, 1600, 38, 17, 22),
    (DECK, 7050, 1500, -9, -12, 33), (CHUNKS[1], 8500, 1750, 30, 0, 48), (DECK, 9500, 1750, 24, 13, 12),
    (CHUNKS[2], 11200, 1500, -50, 4, 14),
    (DECK, 13300, 1450, -16, 15, 20), (CHUNKS[2], 14700, 1250, -34, 0, 38), (DECK, 16150, 1650, 6, -4, 44), (DECK, 17800, 1300, -12, 5, 8),
    (CHUNKS[0], 19500, 1300, 15, -14, 30),
    (COLUMN, 3500, 2500, 0, 0, 0), (COLUMN, 6200, 2350, 0, 5, -9), (COLUMN, 12150, 1900, 0, 0, 0), (COLUMN, 15300, 2300, 30, -22, 14), (COLUMN, 18900, 2350, 0, 0, 0),
    (SMALL[0], 3350, 680, 40, 8, 10), (SMALL[1], 5500, 480, 75, 0, 12), (SMALL[2], 6350, 720, 10, 6, 8), (SMALL[1], 8300, 620, 200, 10, 0),
    (SMALL[0], 9900, 800, 130, 0, 15), (SMALL[2], 10500, 940, 60, -8, 10), (SMALL[1], 12500, 600, 20, 5, 5), (SMALL[0], 14300, 710, 300, 10, 12),
    (SMALL[2], 15600, 800, 95, 0, 14), (SMALL[1], 17300, 520, 160, 6, 0), (SMALL[0], 19100, 620, 15, 0, 10)]
BURIED = 110
SHOWN = 75
# Wrecks: all statics, so they neither explode nor move.
TRUCK = 0x1241EA, (-303, -151, -8, 341, 160, 240)
TRAILER = [(form, (-236, -152, 0, 784, 152, 293)) for form in (0x09F948, 0x0A8495, 0x0A8492)]
FLATBED = 0x0E7C44, (-107, -128, 0, 794, 125, 126)
BUS = 0x2041B8, (-466, -153, -16, 521, 153, 272)
BROKEN_BUS = 0x2041B7, (-466, -153, -13, 432, 153, 285)
VAN = 0x063878, (-231, -111, 0, 208, 97, 207)
COUPE = [(form, (-228, -103, -4, 281, 103, 109)) for form in (0x1B496D, 0x1B496F, 0x1B4970)]
SEDAN = [(form, (-221, -98, -6, 318, 98, 112)) for form in (0x19B425, 0x19B427)]
WAGON = [(form, (-207, -90, -2, 226, 93, 119)) for form in (0x18C302, 0x18C307)]
PICKUP = [(form, (-211, -99, -4, 245, 106, 151)) for form in (0x181E11, 0x183EB1)]
FRAME = 0x1BBFC5, (-256, -90, -44, 137, 90, 16)
# Still on a slab: wreck, number of the piece in PIECES, along it, across it, turn. The town side of a deck is at -792, its curb
# stops what slid down. The base game parks its wrecks 48 above a deck.
ON_SLABS = [
    (BUS, 2, -300, -520, 6), (COUPE[0], 2, 560, 120, 200), (WAGON[0], 0, -900, -610, -4), (PICKUP[0], 1, 300, -615, 3),
    (TRUCK, 6, 150, -560, 184), (SEDAN[0], 6, -620, -610, 8), (SEDAN[1], 8, -450, -610, 176), (COUPE[1], 11, 420, -600, -5),
    (WAGON[1], 11, -500, 250, 150)]
SURFACE = 48
# On the ground: wreck, along the edge, outside it, turn against the edge, roll (90 on its side, 180 on its roof), nose down.
ON_GROUND = [
    (COUPE[2], 2300, 480, 70, 0, 0), (SEDAN[1], 4400, 330, 15, 180, 0), (FRAME, 5100, 400, 120, 0, 0),
    (TRAILER[0], 7000, 560, 12, -90, 0), (TRUCK, 7950, 480, -20, 0, 0), (PICKUP[1], 5950, 420, 160, 0, 0),
    (BROKEN_BUS, 12000, 720, 35, -90, 0), (WAGON[0], 10900, 600, -60, 0, 0), (COUPE[0], 13000, 480, 100, 180, 0),
    (TRAILER[1], 15050, 480, 8, 0, 0), (VAN, 16100, 420, -35, 90, 0), (SEDAN[0], 16750, 480, 75, 0, 0),
    (FLATBED, 18100, 420, -12, 0, 0), (COUPE[1], 19700, 480, 140, 0, 0), (PICKUP[0], 12500, 1000, 20, 0, 55)]
SUNK = 10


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
    layout, corners, turns = [], [], []
    for (form, box), t, out, yaw, lift, lean in PIECES:
        x, y, edge = along(t, out)
        m = turn("z", edge + yaw) @ turn("y", -lift) @ turn("x", lean)
        points = np.array([[i, j, k] for i in (box[0], (box[0] + box[3]) / 2, box[3]) for j in (box[1], box[4]) for k in (box[2], box[5])]) @ m.T
        ground = height(land, points[:, 0] + x, points[:, 1] + y)
        # So deep that both ends reach the ground, but the piece still rests on its lowest corner.
        z = float((ground - points[:, 2]).max()) - BURIED
        ends = [float((points[side, 2] + z - ground[side]).min()) for side in (slice(0, 4), slice(8, 12))]
        z -= max(0.0, max(ends) - 20)
        if box in [b for _, b in SMALL]:        # its box reaches down to the hanging rebar, and only the concrete on top should show
            z = float(ground.mean()) + SHOWN - box[5]
        layout.append((form, x, y, z, *angles(m)))
        corners.append(points + (x, y, z))
        turns.append(m)
    return layout, corners, turns


def box_corners(box):
    return np.array([[i, j, k] for i in (box[0], box[3]) for j in (box[1], box[4]) for k in (box[2], box[5])], float)


def place_wrecks(land, layout, pieces):
    wrecks, corners = [], []
    for (form, box), piece, x, y, yaw in ON_SLABS:
        m = pieces[piece]
        at = np.array(layout[piece][1:4]) + m @ (x, y, SURFACE)
        m = m @ turn("z", yaw)
        wrecks.append((form, *at, *angles(m)))
        corners.append(box_corners(box) @ m.T + at)
    for (form, box), t, out, yaw, roll, nose in ON_GROUND:
        x, y, edge = along(t, out)
        flat = turn("z", edge + yaw)
        # The slope under it, measured over its own length and width.
        rise = [float(height(land, np.array([x + d * 200 * flat[0, i]]), np.array([y + d * 200 * flat[1, i]]))[0]) for i in (0, 1) for d in (1, -1)]
        up = np.cross((*flat[:2, 0] * 400, rise[0] - rise[1]), (*flat[:2, 1] * 400, rise[2] - rise[3]))
        up /= np.linalg.norm(up)
        ahead = np.cross(flat[:, 1], up)
        ahead /= np.linalg.norm(ahead)
        m = np.column_stack([ahead, np.cross(up, ahead), up]) @ turn("y", nose) @ turn("x", roll)
        points = box_corners(box) @ m.T
        middle = points.mean(0)
        x, y = x - middle[0], y - middle[1]
        # Its lowest side rests on the slope, a little sunk in.
        z = float(height(land, np.array([x + middle[0]]), np.array([y + middle[1]]))[0]) - (points @ up).min() + middle[:2] @ up[:2] / up[2] - SUNK
        wrecks.append((form, x, y, z, *angles(m)))
        corners.append(points + (x, y, z))
    return wrecks, corners


def outside(points):
    """How far the nearest of the points stands outside the edge."""
    best = []
    for px, py in points[:, :2]:
        far = []
        for (ax, ay), (bx, by) in zip(EDGE, EDGE[1:]):
            length = math.hypot(bx - ax, by - ay)
            ux, uy = (bx - ax) / length, (by - ay) / length
            s = min(max((px - ax) * ux + (py - ay) * uy, 0), length)
            side = (py - ay) * ux - (px - ax) * uy
            far.append((math.hypot(px - ax - ux * s, py - ay - uy * s), side))
        distance, side = min(far)
        best.append(math.copysign(distance, side))
    return min(best)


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
    layout, corners, turns = place(land)
    wrecks, wreck_corners = place_wrecks(land, layout, turns)
    everything = layout + wrecks
    for (form, *_), c in zip(everything, corners + wreck_corners):
        if outside(c) < 100:
            print(f"WRONG: {form:06X} reaches to {outside(c):.0f} outside the edge, where people walk")
    Path(sys.argv[2]).write_text("".join(f"{form:06X} " + " ".join(f"{v:.2f}" for v in rest) + "\n" for form, *rest in everything), encoding="ascii")
    for (form, x, y, z, *_), c in zip(everything, corners + wreck_corners):
        print(f"{form:06X} at {x:.0f} {y:.0f} {z:.0f}, {(c[:, 2].max() - height(land, x, y)) / METER:.0f} m above the ground")
    bare, covered = seen(land, corners)
    print(f"land far past the north edge shows in {bare:.0%} of the directions without it, {covered:.0%} with it (land only, no trees)")


if __name__ == "__main__":
    main()
