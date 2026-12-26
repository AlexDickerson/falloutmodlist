"""Draws our own scope reticles as .dds files (32 bit color, with mip levels).

    python -B reticle.py <folder>

Writes Empty.dds and IronMan\\Mil.dds: a fine cross with a mark at each tenth of the half height and thick outer bars.
"""
import os
import struct
import sys

import numpy as np

SIZE = 1024


def mil():
    big = SIZE * 2                                        # drawn at double size, then averaged
    x, y = np.meshgrid(np.arange(big) + .5, np.arange(big) + .5)
    x, y = (x - big / 2) / (big / 2), (y - big / 2) / (big / 2)
    ink = np.zeros((big, big), bool)
    for a, b in ((x, y), (y, x)):
        ink |= (abs(a) < .0022) & (abs(b) < .98) & (abs(b) > .012)
        ink |= (abs(a) < .009) & (abs(b) < .98) & (abs(b) > .55)
        for i in range(1, 6):
            for side in (-1, 1):
                ink |= (abs(b - side * i / 10) < .0022) & (abs(a) < (.022 if i == 5 else .014))
    ink |= np.hypot(x, y) < .0035
    alpha = ink.reshape(SIZE, 2, SIZE, 2).mean((1, 3)) * 255
    out = np.zeros((SIZE, SIZE, 4))
    out[..., 3] = alpha
    return out


def dds(path, image):
    levels = [image]
    while levels[-1].shape[0] > 1:
        n = levels[-1].shape[0] // 2
        levels.append(levels[-1].reshape(n, 2, n, 2, 4).mean((1, 3)))
    size = image.shape[0]
    head = b"DDS " + struct.pack("<7I44x", 124, 0x2100F, size, size, size * 4, 0, len(levels))
    head += struct.pack("<8I", 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    head += struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(head + b"".join(np.rint(x).astype(np.uint8).tobytes() for x in levels))


if __name__ == "__main__":
    dds(os.path.join(sys.argv[1], "Empty.dds"), np.zeros((4, 4, 4)))
    dds(os.path.join(sys.argv[1], "IronMan", "Mil.dds"), mil())
