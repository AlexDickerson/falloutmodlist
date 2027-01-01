"""Makes the haze along the edge of an area: our own model, one upright card, and its texture.

    python -B edge_haze.py <the plugin's data folder, f4se/plugins/areas/data/Areas>

The card is 512 units long (x), stands on the ground (z) and can be seen from both sides. src/Edge.cpp places, tints and fades it.
"""
import struct
import sys
from pathlib import Path

import numpy as np

LONG, TALL, BELOW = 512, 230, 30        # units; 70 are a meter. BELOW is how deep it reaches into the ground
TINT = 0.70, 0.40, 0.28, 1              # rust, so that it isn't taken for the weather's own fog
WIDTH, HEIGHT = 512, 256                # texture
AUTHOR = b"AlexDickerson\0"
STRINGS = ["AreasEdgeHaze", "Haze"]


def half(v):
    return struct.pack("<e", v)


def byte(v):
    return struct.pack("<B", round((v + 1) / 2 * 255))


def text(t):
    return struct.pack("<I", len(t)) + t.encode()


def vertex(x, z, u, v):
    # position, bitangent x, uv, normal + bitangent y, tangent + bitangent z: 20 bytes. The normal points up, so both sides are lit alike.
    return (half(x) + half(0) + half(z) + half(0) + half(u) + half(v)
            + byte(0) + byte(0) + byte(1) + byte(1) + byte(1) + byte(0) + byte(0) + byte(0))


def place():
    return struct.pack("<3f", 0, 0, 0) + struct.pack("<9f", 1, 0, 0, 0, 1, 0, 0, 0, 1) + struct.pack("<f", 1) + struct.pack("<i", -1)


def node():
    return struct.pack("<iIi", 0, 0, -1) + struct.pack("<I", 0xE) + place() + struct.pack("<Ii", 1, 1)


def shape():
    side, top = LONG / 2, TALL - BELOW
    points = [vertex(-side, -BELOW, 0, 1), vertex(side, -BELOW, 1, 1), vertex(side, top, 1, 0), vertex(-side, top, 0, 0)]
    faces = [(0, 1, 2), (0, 2, 3)]
    data = b"".join(points) + b"".join(struct.pack("<3H", *f) for f in faces)
    size = len(points[0])
    # vertex size and offsets in 4-byte units: uv 2, normal 3, tangent 4; flags: vertex, uv, normal, tangent
    desc = size // 4 | 2 << 8 | 3 << 16 | 4 << 20 | (1 | 2 | 8 | 16) << 44
    middle = (top - BELOW) / 2
    head = struct.pack("<iIi", 1, 0, -1) + struct.pack("<I", 0xE) + place()
    head += struct.pack("<4f", 0, 0, middle, (side ** 2 + (TALL / 2) ** 2) ** 0.5) + struct.pack("<3i", -1, 2, 3)
    return head + struct.pack("<QIHI", desc, len(faces), len(points), len(data)) + data


def shader():
    # An effect shader without a material file. Order as in Fallout 4 files (stream 130).
    return (struct.pack("<iIi", -1, 0, -1)
            + struct.pack("<II", 0xC0000000, 0x00000010)            # depth test, soft where it meets the ground; two sided
            + struct.pack("<4f", 0, 0, 1, 1)                         # uv offset and scale
            + text("textures\\Areas\\EdgeHaze.dds")
            + struct.pack("<I", 0 | 200 << 8)                        # clamp; mostly lit by the scene, so it is dim at night
            + struct.pack("<4f", 1, 1, 1, 1)                         # falloff: full from every side
            + struct.pack("<4f", *TINT) + struct.pack("<f", 1)
            + struct.pack("<f", 60)                                  # soft falloff depth
            + text("") + text("") + text("") + text("") + struct.pack("<f", 1))


def alpha():
    return struct.pack("<iIi", -1, 0, -1) + struct.pack("<HB", 0x10ED, 0)      # plain blending


def model():
    blocks = [("BSFadeNode", node()), ("BSTriShape", shape()), ("BSEffectShaderProperty", shader()), ("NiAlphaProperty", alpha())]
    b = b"Gamebryo File Format, Version 20.2.0.7\n" + struct.pack("<IBIII", 0x14020007, 1, 12, len(blocks), 130)
    b += bytes([len(AUTHOR)]) + AUTHOR + b"\x01\0" * 3
    b += struct.pack("<H", len(blocks)) + b"".join(text(kind) for kind, _ in blocks)
    b += struct.pack("<4H", *range(4)) + struct.pack("<4I", *(len(d) for _, d in blocks))
    b += struct.pack("<II", len(STRINGS), max(map(len, STRINGS))) + b"".join(text(s) for s in STRINGS)
    return b + struct.pack("<I", 0) + b"".join(d for _, d in blocks) + struct.pack("<Ii", 1, 0)


def noise():
    """Clouds from a few sizes of random spots, wider than tall. 0 to 1."""
    random, total = np.random.default_rng(7), np.zeros((HEIGHT, WIDTH))
    for size, weight in ((4, 1), (8, .6), (16, .35), (32, .15)):
        grid = random.random((size + 1, size + 1))
        y, x = np.linspace(0, size, HEIGHT, endpoint=False), np.linspace(0, size, WIDTH, endpoint=False)
        j, i = y.astype(int), x.astype(int)
        fy, fx = (t * t * (3 - 2 * t) for t in (y - j, x - i))
        fy = fy[:, None]
        total += weight * ((grid[j][:, i] * (1 - fx) + grid[j][:, i + 1] * fx) * (1 - fy)
                           + (grid[j + 1][:, i] * (1 - fx) + grid[j + 1][:, i + 1] * fx) * fy)
    return (total - total.min()) / (total.max() - total.min())


def haze():
    up = np.linspace(1, 0, HEIGHT)[:, None]
    clouds = noise()
    # Thick at the ground, gone at the top. The clouds decide how high it reaches, so the upper edge is uneven.
    body = np.clip(1 - up / (0.45 + 0.5 * clouds), 0, 1) ** 1.3 * (0.65 + 0.35 * clouds)
    ends = np.sin(np.linspace(0, np.pi, WIDTH)) ** 2        # two cards half a length apart add up to an even band
    return np.clip(body * ends, 0, 1)


def texture():
    level, data = np.dstack([np.ones((HEIGHT, WIDTH, 3)), haze()]), b""
    count = 0
    while True:
        data += (level * 255).round().astype(np.uint8).tobytes()
        count += 1
        h, w = level.shape[:2]
        if h == w == 1:
            break
        level = level.reshape(max(h // 2, 1), min(h, 2), max(w // 2, 1), min(w, 2), 4).mean((1, 3))
    kind = struct.pack("<8I", 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    head = struct.pack("<7I", 124, 0x2100F, HEIGHT, WIDTH, WIDTH * 4, 0, count) + bytes(44) + kind
    return b"DDS " + head + struct.pack("<5I", 0x401008, 0, 0, 0, 0) + data


def main(folder):
    for name, content in (("Meshes/Areas/EdgeHaze.nif", model()), ("Textures/Areas/EdgeHaze.dds", texture())):
        file = Path(folder) / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
        print(f"{name}: {len(content)} bytes")


if __name__ == "__main__":
    main(sys.argv[1])
