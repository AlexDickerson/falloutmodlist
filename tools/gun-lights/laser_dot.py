"""Draws the laser dot's texture for the GunLights plugin: a small hot middle in a wide faint glow.

python laser_dot.py [--core 0.09] [--glow 0.008] [--peak 1] [--out <LaserDot.dds>] [--preview <picture.png>]

The game multiplies the color with the alpha channel, so each holds the square root of the brightness. That leaves more
steps for the faint glow. Core is the middle's width as a part of the dot's radius, glow the brightness around it, peak the brightness of the
middle (less than 1 leaves the glow alone, to tell our glow from the game's bloom around bright things).
"""
import argparse
import pathlib
import struct

import numpy as np

SIZE = 128
OUT = pathlib.Path(__file__).parents[2] / "f4se/plugins/visuals/gun-lights/data/GunLights/Textures/GunLights/LaserDot.dds"


def shape(core, glow, peak=1.0, size=SIZE):
    at = (np.arange(size) + 0.5) / size * 2 - 1
    r = np.hypot(*np.meshgrid(at, at))
    return (peak - glow) * np.exp(-(r / core) ** 2 / 2) + glow * np.clip(1 - r, 0, 1) ** 2


def dds(path, light):
    levels = []
    while True:
        value = np.round(np.sqrt(light) * 255).astype("u1")
        levels.append(np.repeat(value[..., None], 4, axis=2).tobytes())
        if len(light) == 1:
            break
        light = light.reshape(len(light) // 2, 2, -1, 2).mean((1, 3))
    head = b"DDS " + struct.pack("<7I44x", 124, 0x2100F, SIZE, SIZE, SIZE * 4, 0, len(levels))
    head += struct.pack("<8I", 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000) + struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(head + b"".join(levels))


def preview(path, light):
    """Red, green and blue on dark, middling and bright ground, clipped like a screen. The game's own tone curve differs."""
    from PIL import Image
    rows = []
    for ground in (0.02, 0.2, 0.55):
        row = []
        for color in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            tint = np.array(color) * (1 - 0.12) + 0.12
            row.append(np.clip(ground + 10 * light[..., None] * tint, 0, 1))
        rows.append(np.hstack(row))
    Image.fromarray((np.vstack(rows) ** (1 / 2.2) * 255).astype("u1")).resize((768, 768), Image.Resampling.BICUBIC).save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--core", type=float, default=0.09)
    ap.add_argument("--glow", type=float, default=0.008)
    ap.add_argument("--peak", type=float, default=1.0)
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    ap.add_argument("--preview", type=pathlib.Path)
    a = ap.parse_args()
    dds(a.out, shape(a.core, a.glow, a.peak))
    if a.preview:
        preview(a.preview, shape(a.core, a.glow, a.peak))
