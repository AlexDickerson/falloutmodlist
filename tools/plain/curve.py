"""Curved streets. The game has no set of gentle curves, so the straight rural road mesh is bent along an arc.

A curved road is a spine: a chain of steps one road piece long, each turning by a few fixed angles, so it needs only a
handful of meshes and its pieces meet exactly. Streets are laid out on a flat grid as before and the spine carries the
grid along: a point's place along the grid is its distance along the spine, and its place across stays its distance
from it. So a street beside the main one stays parallel to it, a cross street stays square to both, and junctions fit.
Where a junction stands the spine runs straight.
"""
import math
import struct

import numpy as np

import lod
import shortgrass

PIECE = 1024
STEP = math.radians(5)          # every bend turns a whole number of these over one spine step
MOST = 3 * STEP                 # sharpest turn of a drawn road; automatic streets use one STEP


class Spine:
    """`turns` are per step, counterclockwise seen from above. `axis` is 0 if the flat grid's spine runs along x, 1
    along y; `start` is its flat (x, y) where the first step begins, and `hold` the step boundary that stays put and
    keeps the axis' heading."""

    def __init__(self, axis, start, turns, hold=None, heading=None):
        self.axis, self.start, self.turns = axis, start, list(turns)
        self.base = math.pi / 2 if axis else 0.0
        n = len(self.turns)
        hold = n // 2 if hold is None else hold
        self.heading = [0.0] * (n + 1)
        for i in range(n):
            self.heading[i + 1] = self.heading[i] + self.turns[i]
        first = (self.base if heading is None else heading) - self.heading[hold]
        self.heading = [h + first for h in self.heading]
        points = [(0.0, 0.0)]
        for i in range(n):
            points.append(self.arc(points[i], self.heading[i], self.turns[i], PIECE))
        flat = [start[0], start[1]]
        flat[axis] += hold * PIECE
        shift = (flat[0] - points[hold][0], flat[1] - points[hold][1])
        self.points = [(x + shift[0], y + shift[1]) for x, y in points]

    def arc(self, p, heading, turn, s):
        """The point `s` along a step that starts at `p`."""
        if abs(turn) < 1e-9:
            return p[0] + math.cos(heading) * s, p[1] + math.sin(heading) * s
        r = PIECE / turn
        end = heading + s / r
        return p[0] + r * (math.sin(end) - math.sin(heading)), p[1] - r * (math.cos(end) - math.cos(heading))

    def place(self, x, y):
        """A flat grid point's place in the world and how far its surroundings turned (counterclockwise)."""
        along = (x, y)[self.axis] - self.start[self.axis]
        across = (y - self.start[1]) if self.axis == 0 else (self.start[0] - x)        # to the spine's left
        i = max(0, min(int(along // PIECE), len(self.turns) - 1))
        s = along - i * PIECE
        turn = self.turns[i] if 0 <= s <= PIECE else 0.0
        if s > PIECE:                               # past the last step: straight on
            p, heading = self.points[-1], self.heading[-1]
            s -= PIECE
        else:
            p, heading = self.points[i], self.heading[i]
        px, py = self.arc(p, heading, turn, s)
        h = heading + turn * s / PIECE
        return px - math.sin(h) * across, py + math.cos(h) * across, h - self.base

    def bend(self, x, y, length):
        """(angle, length on the ground) of the road that lies along the spine's direction around a flat point."""
        along = (x, y)[self.axis] - self.start[self.axis]
        across = (y - self.start[1]) if self.axis == 0 else (self.start[0] - x)
        i = int(along // PIECE)
        if not 0 <= i < len(self.turns) or not self.turns[i]:
            return 0.0, length
        angle = self.turns[i] * length / PIECE
        return angle, length - angle * across       # outside the curve it is longer, inside shorter


class Straight:
    """No curve: the flat grid is the world."""

    def place(self, x, y):
        return x, y, 0.0

    def bend(self, x, y, length):
        return 0.0, length


def smooth(points, rounds=4):
    """A polyline with its corners cut round (Chaikin), ends kept."""
    for _ in range(rounds):
        out = [points[0]]
        for a, b in zip(points, points[1:]):
            out += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
        points = out + [points[-1]]
    return points


def along(points, s):
    """The point `s` units along a polyline."""
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        if s <= length and length:
            return a[0] + (b[0] - a[0]) * s / length, a[1] + (b[1] - a[1]) * s / length
        s -= length
    return points[-1]


def follow(points, steps, straight=(), most=MOST):
    """(start heading, turns) of a spine of `steps` that keeps close to a polyline from its first point. Steps in
    `straight` may not turn."""
    end = along(points, PIECE)
    heading = start = math.atan2(end[1] - points[0][1], end[0] - points[0][0])
    p, turns = points[0], []
    for i in range(steps):
        aim = along(points, (i + 2) * PIECE)
        want = math.atan2(aim[1] - p[1], aim[0] - p[0])
        off = (want - heading + math.pi) % (2 * math.pi) - math.pi
        turn = 0.0 if i in straight else max(-most, min(most, round(off / STEP) * STEP))
        turns.append(turn)
        p = Spine.arc(None, p, heading, turn, PIECE)
        heading += turn
    return start, turns


def name(angle, length):
    return "IronManBend_%s%d_%d" % ("L" if angle > 0 else "R", round(abs(math.degrees(angle)) * 10), round(length))


def bend_nif(data, angle, length):
    """The straight road mesh (PIECE long along x, its middle at the origin) bent to turn `angle` counterclockwise
    over `length` units. Returns (mesh, bounds). Collision is taken off: the ground under it carries the player."""
    head, blocks, strings, footer = lod.parse_bytes(data)
    types = shortgrass.block_types(head, len(blocks))
    blocks = list(blocks)
    low, high = np.full(3, 1e9), np.full(3, -1e9)
    k = angle / length
    for i, (kind, block) in enumerate(zip(types, blocks)):
        if kind.endswith(b"Node"):
            b = bytearray(block)
            extra = struct.unpack_from("<I", b, 4)[0]
            struct.pack_into("<i", b, 8 + 4 * extra + 4 + 4 + 12 + 36 + 4, -1)       # collision object
            blocks[i] = bytes(b)
            continue
        if kind not in shortgrass.SHAPES:
            continue
        b = bytearray(block)
        extra = struct.unpack_from("<I", b, 4)[0]
        p = 8 + 4 * extra + 4 + 4
        move = np.array(struct.unpack_from("<3f", b, p))
        sphere_at = p + 12 + 36 + 4 + 4
        p = sphere_at + 16 + 12
        desc, _, count, size = struct.unpack_from("<QIHI", b, p)
        p += 18
        stride, flags = (desc & 0xF) * 4, desc >> 44
        if not size or not flags & 0x10 or flags & 0x400:       # the editor's marker has no tangents
            continue
        raw = np.frombuffer(b, np.uint8, count * stride, p).reshape(count, stride).copy()
        xyzw = np.ascontiguousarray(raw[:, :8]).view("<f2").astype(float)
        v = xyzw[:, :3] + move
        s, side = v[:, 0] * length / PIECE, v[:, 1].copy()
        phi = k * s
        v[:, 0] = np.sin(phi) / k - side * np.sin(phi)
        v[:, 1] = (1 - np.cos(phi)) / k + side * np.cos(phi)
        low, high = np.minimum(low, v.min(0)), np.maximum(high, v.max(0))
        c, sn = np.cos(phi), np.sin(phi)

        def turned(x, y):
            return x * c - y * sn, x * sn + y * c

        packed = lambda a: np.clip(np.round((a + 1) * 127.5), 0, 255).astype(np.uint8)
        nx, ny = turned(raw[:, 12] / 127.5 - 1, raw[:, 13] / 127.5 - 1)
        tx, ty = turned(raw[:, 16] / 127.5 - 1, raw[:, 17] / 127.5 - 1)
        bx, by = turned(xyzw[:, 3], raw[:, 15] / 127.5 - 1)
        raw[:, 12], raw[:, 13], raw[:, 16], raw[:, 17] = packed(nx), packed(ny), packed(tx), packed(ty)
        raw[:, 15] = packed(by)
        out = np.concatenate([v - move, bx[:, None]], 1).astype("<f2")
        raw[:, :8] = out.view(np.uint8)
        b[p:p + count * stride] = raw.tobytes()
        centre = (v.min(0) + v.max(0)) / 2 - move
        radius = float(np.linalg.norm(v - move - centre, axis=1).max())
        struct.pack_into("<4f", b, sphere_at, *centre, radius)
        blocks[i] = bytes(b)
    mesh = head + struct.pack("<%dI" % len(blocks), *map(len, blocks)) + strings + b"".join(blocks) + footer
    return mesh, [int(math.floor(x)) for x in low] + [int(math.ceil(x)) for x in high]
