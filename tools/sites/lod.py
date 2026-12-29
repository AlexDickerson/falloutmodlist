"""Distant terrain for a new worldspace: LODSettings, one mesh (.BTR) per block and level, textures.

The mesh layout is read from one of the game's own terrain BTR files: a block of N x N cells is
drawn in local units 0..4096 and scaled by N, with heights divided by N.
"""
import os
import struct

import numpy as np

SPAN = 64                   # cells across the distant terrain
LEVELS = (4, 8, 16)
VERTS = 65                  # per side of a block
GROUND = (64, 57, 52)       # the ground color of the game's distant terrain west of the city


def parse(path):
    with open(path, "rb") as f:
        return parse_bytes(f.read())


def parse_bytes(b):
    """A NIF as (header before block sizes, types of blocks, blocks, strings part, footer)."""
    p = b.index(b"\n") + 1
    start = p + 17
    _, endian, _, blocks, stream = struct.unpack_from("<IBIII", b, p)
    p = start
    for _ in range(3 + (stream == 130)):
        p += 1 + b[p]
    types = struct.unpack_from("<H", b, p)[0]
    p += 2
    for _ in range(types):
        p += 4 + struct.unpack_from("<I", b, p)[0]
    p += 2 * blocks
    sizes_at = p
    sizes = struct.unpack_from("<%dI" % blocks, b, p)
    p += 4 * blocks
    strings_at = p
    n = struct.unpack_from("<I", b, p)[0]
    p += 8
    for _ in range(n):
        p += 4 + struct.unpack_from("<I", b, p)[0]
    p += 4 + 4 * struct.unpack_from("<I", b, p)[0]
    strings = b[strings_at:p]
    out = []
    for size in sizes:
        out.append(b[p:p + size])
        p += size
    return b[:sizes_at], out, strings, b[p:]


def texture_set(old, paths):
    n = struct.unpack_from("<I", old)[0]
    paths = paths + [""] * (n - len(paths))
    return struct.pack("<I", n) + b"".join(struct.pack("<I", len(p)) + p.encode() for p in paths)


def shape(old, z, level):
    """The template's BSTriShape with our 65 x 65 grid of heights z (world units, south row first)."""
    at = old.index(bytes.fromhex("0302000000300000"))
    head = bytearray(old[:at + 8])
    step = 4096 / (VERTS - 1)
    local = (z / level).astype(np.float32)
    ys, xs = np.meshgrid(np.arange(VERTS) * step, np.arange(VERTS) * step, indexing="ij")
    verts = np.zeros((VERTS, VERTS, 6), "<f2")
    verts[..., 0], verts[..., 1], verts[..., 2] = xs, ys, local
    verts[..., 4], verts[..., 5] = xs / 4096, 1 - ys / 4096
    j, i = np.meshgrid(np.arange(VERTS - 1), np.arange(VERTS - 1), indexing="ij")
    a = (j * VERTS + i).ravel()
    tris = np.concatenate([np.stack([a, a + 1, a + VERTS + 1], 1), np.stack([a, a + VERTS + 1, a + VERTS], 1)])
    # The scale sits just before the collision reference and the bounding sphere.
    struct.pack_into("<f", head, 16 + 12 + 36, float(level))
    mid = float(local.max() + local.min()) / 2
    radius = float(np.sqrt(2 * 2048 ** 2 + ((local.max() - local.min()) / 2) ** 2))
    struct.pack_into("<4f", head, 16 + 12 + 36 + 4 + 4, 2048, 2048, mid, radius)
    data = verts.tobytes() + tris.astype("<u2").tobytes()
    return bytes(head) + struct.pack("<IHI", len(tris), VERTS * VERTS, len(data)) + data


def bc1(rgb):
    """BC1 blocks of an RGB image whose sides are multiples of four."""
    h, w, _ = rgb.shape
    t = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3).astype(int)
    pack = lambda c: ((c[:, 0] >> 3) << 11) | ((c[:, 1] >> 2) << 5) | (c[:, 2] >> 3)
    hi, lo = t.max(1), t.min(1)
    c0, c1 = pack(hi), pack(lo)
    palette = np.stack([hi, lo, (2 * hi + lo) // 3, (hi + 2 * lo) // 3], 1)
    index = ((t[:, :, None] - palette[:, None]) ** 2).sum(-1).argmin(-1)
    index[c0 == c1] = 0
    bits = (index << (2 * np.arange(16))).sum(1)
    out = np.zeros(len(t), [("a", "<u2"), ("b", "<u2"), ("i", "<u4")])
    out["a"], out["b"], out["i"] = c0, c1, bits
    return out.tobytes()


def dds(path, rgb):
    size = rgb.shape[0]
    mips, image = [], rgb.astype(float)
    while image.shape[0] >= 4:
        mips.append(bc1(np.clip(image, 0, 255).astype(np.uint8)))
        image = (image[::2, ::2] + image[1::2, ::2] + image[::2, 1::2] + image[1::2, 1::2]) / 4
    head = b"DDS " + struct.pack("<7I", 124, 0xA1007, size, size, len(mips[0]), 0, len(mips)) + bytes(44)
    head += struct.pack("<II4s5I", 32, 4, b"DXT1", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(head + b"".join(mips))


def write(out, world, sw, ground, normals, template, color=GROUND):
    """color: RGB, or a function (x, y) -> RGB at world positions."""
    meshes = os.path.join(out, "Meshes", "Terrain", world)
    textures = os.path.join(out, "Textures", "Terrain", world)
    for folder in (meshes, textures, os.path.join(out, "LODSettings")):
        os.makedirs(folder, exist_ok=True)
    with open(os.path.join(out, "LODSettings", world + ".LOD"), "wb") as f:
        f.write(struct.pack("<hhiii", sw[0], sw[1], SPAN, LEVELS[0], LEVELS[-1]))
    if not callable(color):     # one color everywhere: one tile, shared by all blocks
        rand = np.random.default_rng(1)
        speckle = np.repeat(np.repeat(rand.normal(0, 7, (64, 64)), 4, 0), 4, 1) + rand.normal(0, 4, (256, 256))
        dds(os.path.join(textures, "ground.dds"), np.clip(np.array(color) + speckle[..., None], 0, 255))
    head, blocks, strings, footer = parse(template)
    if len(blocks) != 6:      # the blocks are replaced by number; another layout makes a mesh that crashes the game
        raise SystemExit("%s is not a plain terrain BTR: take one with 6 blocks (land only, no water)" % template)
    for level in LEVELS:
        width = level * 4096
        for y in range(sw[1], sw[1] + SPAN, level):
            for x in range(sw[0], sw[0] + SPAN, level):
                name = "%s.%d.%d.%d" % (world, level, x, y)
                axis = np.arange(VERTS) * width / (VERTS - 1)
                gx, gy = np.meshgrid(x * 4096 + axis, y * 4096 + axis)
                z = ground(gx, gy) - 24         # just under the loaded land
                # Model space normals, north row first: red east, green up, blue north.
                mid = (np.arange(128) + .5) * width / 128
                tx, ty = np.meshgrid(x * 4096 + mid, y * 4096 + mid[::-1])
                n = normals(ground, tx, ty, width / 128)
                dds(os.path.join(textures, name + "_msn.dds"), (n[..., [0, 2, 1]] + 1) * 127.5)
                diffuse = "ground"
                if callable(color):
                    # A texture per block from world positions, so no pattern repeats across the land.
                    diffuse = name + "_d"
                    mid = (np.arange(256) + .5) * width / 256
                    tx, ty = np.meshgrid(x * 4096 + mid, y * 4096 + mid[::-1])
                    grain = np.random.default_rng([level, x + 4096, y + 4096]).normal(0, 4, (256, 256))
                    dds(os.path.join(textures, diffuse + ".dds"),
                        np.clip(color(tx, ty) + grain[..., None], 0, 255))
                new = list(blocks)
                new[1] = shape(blocks[1], z, level)
                new[3] = texture_set(blocks[3], ["Data\\Textures\\Terrain\\%s\\%s.dds" % (world, diffuse),
                                                 "Data\\Textures\\Terrain\\%s\\%s_msn.dds" % (world, name)])
                half = width / 2
                new[5] = struct.pack("<6f", half, half, (z.max() + z.min()) / 2, half, half,
                                     (z.max() - z.min()) / 2 + 1)
                sizes = struct.pack("<%dI" % len(new), *map(len, new))
                with open(os.path.join(meshes, name + ".BTR"), "wb") as f:
                    f.write(head + sizes + strings + b"".join(new) + footer)
