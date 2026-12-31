"""Broken and boarded-up windows: copies of the smalltown window whose frames show a picture of our own.

Changing the window's glass does nothing in game (swapping its material, or giving the pane shape another, left every
window looking whole). The frames do draw, as a decal, so the damage is painted into copies of the frame's own
picture: dark holes with glass left around them, or plywood nailed inside the frame.
"""
import io
import os
import random
import struct

import numpy as np

import lod
import shortgrass

SOURCE = "Architecture\\Buildings\\Smalltown\\Bld02AddWin01.nif"
MATERIAL = "Architecture\\Buildings\\WindowFrameDecal01.BGSM"
FRAMES = b"WindowFrameDecal01.BGSM"
SHEETS = ["Textures\\Architecture\\Buildings\\%s_d.dds" % n for n in ("reswindowsheet", "windowplywood01")]
OURS = "IronManTown\\WindowDamage.BGSM"
TEXTURES = ["IronManTown\\windowdamage_%s.dds" % k for k in "dns"]
# The frames' cells of our picture each variant's three windows show: 0 and 1 are smashed, 2 and 3 boarded.
KINDS = {"Bld02AddWin01_Broken1": (0, 1, 0), "Bld02AddWin01_Broken2": (1, 0, 1), "Bld02AddWin01_Broken3": (0, 0, 1),
         "Bld02AddWin01_Plywood1": (2, 3, 2), "Bld02AddWin01_Plywood2": (3, 2, 3)}


def path(name):
    return "IronManTown\\%s.nif" % name


def mesh(data, name):
    """The window's mesh as the variant `name`."""
    head, blocks, strings, footer = lod.parse_bytes(data)
    blocks = list(blocks)
    shapes = [i for i, kind in enumerate(shortgrass.block_types(head, len(blocks))) if kind in shortgrass.SHAPES]
    b = bytearray(blocks[shapes[1]])            # the glass panes come first, the frames second
    p = 8 + 4 * struct.unpack_from("<I", b, 4)[0] + 4 + 4
    desc = struct.unpack_from("<Q", b, p + 84)[0]
    p, stride, at = p + 102, (desc & 0xF) * 4, (desc >> 8 & 0xF) * 4
    for window, cell in enumerate(KINDS[name]):
        corners = [p + v * stride + at for v in range(4 * window, 4 * window + 4)]
        uv = np.array([struct.unpack_from("<2e", b, c) for c in corners])
        uv = (uv - uv.min(0)) / np.ptp(uv, axis=0) * (.25, 1.0) + (cell / 4, 0.0)
        for c, value in zip(corners, uv):
            struct.pack_into("<2e", b, c, *value)
    blocks[shapes[1]] = bytes(b)
    end = strings.index(FRAMES) + len(FRAMES)
    start = strings.lower().rindex(b"c:\\", 0, end)
    was = strings[start:end]
    now = was[:was.lower().index(b"materials\\") + 10] + OURS.encode()
    strings = strings.replace(struct.pack("<I", len(was)) + was, struct.pack("<I", len(now)) + now)
    return head + struct.pack("<%dI" % len(blocks), *map(len, blocks)) + strings + b"".join(blocks) + footer


def inside(xs, ys, corners):
    """Which points lie in a polygon."""
    out = np.zeros(xs.shape, bool)
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        if y1 != y2:
            out ^= ((y1 > ys) != (y2 > ys)) & (xs < x1 + (ys - y1) * (x2 - x1) / (y2 - y1))
    return out


def cells(sheet, plywood):
    """The four damaged windows side by side, RGBA. `sheet` and `plywood` are the game's two pictures."""
    from PIL import Image
    rng = random.Random(11)
    w, h = 256, 512
    crop = lambda im, box: im.crop(tuple(round(v * im.width) for v in box)).resize((w, h))
    frame = np.array(crop(sheet, (.201, .008, .399, .386)), float)          # where the frames' corners are
    ys, xs = np.mgrid[0:h, 0:w].astype(float)
    xs, ys = xs / w, ys / h
    opening = (xs > .14) & (xs < .86) & (ys > .08) & (ys < .9)              # within the frame's own wood
    out = []
    for reach in (.9, .65):                     # smashed: how far the hole goes towards the frame
        dust = np.array([[rng.uniform(-7, 7) for _ in range(w)] for _ in range(h)])[..., None]
        glass = np.array([92.0, 100, 104]) - 30 * ys[..., None] + dust
        middle = rng.uniform(.42, .58), rng.uniform(.4, .6)
        corners = []
        for i in range(13):
            a = 2 * np.pi * (i + rng.uniform(-.45, .45)) / 13
            r = reach * rng.uniform(.6, 1.15)
            corners.append((middle[0] + .42 * r * np.cos(a), middle[1] + .45 * r * np.sin(a)))
        hole = inside(xs, ys, corners) & opening
        rim = inside(xs, ys, [(middle[0] + (x - middle[0]) * 1.08, middle[1] + (y - middle[1]) * 1.06)
                              for x, y in corners]) & opening & ~hole
        cell = frame.copy()
        pane = opening & (frame[..., 3] < 160)
        cell[pane] = np.concatenate([glass, np.full((h, w, 1), 255.0)], 2)[pane]
        cell[rim & pane, :3] = (158, 168, 170)          # the broken edges catch the light
        cell[hole] = np.concatenate([10 + 8 * ys[..., None] + dust * .3] * 3 + [np.full((h, w, 1), 255.0)], 2)[hole]
        out.append(cell)
    for u in (.015, .345):                      # boarded: a board of the plywood sheet inside the frame
        board = np.array(crop(plywood, (u, .03, u + .30, .45)), float)
        cell = frame.copy()
        cover = (xs > .12) & (xs < .88) & (ys > .07) & (ys < .91)
        cell[cover, :3] = board[cover, :3]
        cell[cover, 3] = 255
        out.append(cell)
    return Image.fromarray(np.clip(np.concatenate(out, 1), 0, 255).astype(np.uint8), "RGBA")


def dds(image):
    """An uncompressed DDS of an RGBA picture, with its smaller copies."""
    from PIL import Image
    levels, level = [], image
    while True:
        levels.append(level.tobytes("raw", "BGRA"))
        if level.width == 1 and level.height == 1:
            break
        level = level.resize((max(1, level.width // 2), max(1, level.height // 2)), Image.BOX)
    return (b"DDS " + struct.pack("<7I44x", 124, 0x2100F, image.height, image.width, image.width * 4, 0, len(levels))
            + struct.pack("<2I4s5I", 32, 0x41, bytes(4), 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
            + struct.pack("<5I", 0x401008, 0, 0, 0, 0) + b"".join(levels))


def write(site, names, glazed, material, textures):
    """The variants' meshes, their material and pictures, as files the site brings along. `glazed` is the window's
    mesh, `material` the bytes of MATERIAL, `textures` the DDS files of SHEETS."""
    from PIL import Image

    def put(data, *parts):
        where = os.path.join(site, "files", *parts)
        os.makedirs(os.path.dirname(where), exist_ok=True)
        with open(where, "wb") as f:
            f.write(data)

    for name in names:
        put(mesh(glazed, name), "Meshes", path(name))
    sheet, plywood = (Image.open(io.BytesIO(t)).convert("RGBA") for t in textures)
    put(dds(cells(sheet, plywood)), "Textures", TEXTURES[0])
    # A flat relief and a dull surface: the game's own are laid out for its sheet, not ours.
    put(dds(Image.new("RGBA", (4, 4), (128, 128, 255, 255))), "Textures", TEXTURES[1])
    put(dds(Image.new("RGBA", (4, 4), (20, 40, 0, 255))), "Textures", TEXTURES[2])
    for old, new in zip(("_d.dds", "_n.dds", "_s.dds"), TEXTURES):
        start = material.lower().index(b"reswindowsheet" + old.encode())
        first = material.lower().rindex(b"architecture", 0, start)
        material = shortgrass.repoint(material, material[first:start + len("reswindowsheet") + len(old)].decode(), new)
    put(material, "Materials", OURS)


if __name__ == "__main__":      # windows.py <Data folder> <out.png>: the four cells, over a brick color
    import glob
    import sys
    from PIL import Image
    archives = sorted(glob.glob(os.path.join(sys.argv[1], "*Textures*.ba2")))
    sheet, plywood = (Image.open(io.BytesIO(shortgrass.texture(archives, n))).convert("RGBA") for n in SHEETS)
    image = cells(sheet, plywood)
    back = Image.new("RGBA", image.size, (150, 110, 70, 255))
    back.alpha_composite(image)
    back.save(sys.argv[2])
