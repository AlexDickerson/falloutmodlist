"""Writes our own lens model for True Through Scope: a flat round disc, radius 1, facing the eye (-Y).

    python -B lens_model.py <out.nif>

The mod looks for a shape named TTSEffectShape and draws its picture on it, so the disc only marks the place.
Settings files give its place and its scale (= the radius in game units).
"""
import math
import struct
import sys

SIDES = 64
STRINGS = ["IronManLens", "TTSEffectShape"]
AUTHOR = b"AlexDickerson\0"


def half(v):
    return struct.pack("<e", v)


def byte(v):
    return struct.pack("<B", round((v + 1) / 2 * 255))


def vertex(x, z, u, v):
    # position (half), bitangent x, uv, normal + bitangent y, tangent + bitangent z: 20 bytes
    return (half(x) + half(0) + half(z) + half(1)                     # tangent (1,0,0), bitangent (0,0,1)
            + half(u) + half(v)
            + byte(0) + byte(-1) + byte(0) + byte(0)
            + byte(1) + byte(0) + byte(0) + byte(1))


def shape():
    # The first vertex carries the marker coordinates that older versions of the mod search for.
    points = [vertex(0, 0, .415411, .189191)]
    for i in range(SIDES):
        a = 2 * math.pi * i / SIDES
        points.append(vertex(math.cos(a), math.sin(a), .5 + .5 * math.cos(a), .5 - .5 * math.sin(a)))
    # seen from -Y, counterclockwise
    faces = [(0, 1 + i, 1 + (i + 1) % SIDES) for i in range(SIDES)]
    data = b"".join(points) + b"".join(struct.pack("<3H", *f) for f in faces)
    size = len(points[0])
    # vertex size and offsets in 4-byte units: uv 2, normal 3, tangent 4; flags: vertex, uv, normal, tangent
    desc = size // 4 | 2 << 8 | 3 << 16 | 4 << 20 | (1 | 2 | 8 | 16) << 44
    head = struct.pack("<iIi", 1, 0, -1) + struct.pack("<I", 0xE)
    head += struct.pack("<3f", 0, 0, 0) + struct.pack("<9f", 1, 0, 0, 0, 1, 0, 0, 0, 1) + struct.pack("<f", 1)
    head += struct.pack("<i", -1) + struct.pack("<4f", 0, 0, 0, 1) + struct.pack("<3i", -1, 2, 3)
    return head + struct.pack("<QIHI", desc, len(faces), len(points), len(data)) + data


def node():
    return (struct.pack("<iIi", 0, 0, -1) + struct.pack("<I", 0xE) + struct.pack("<3f", 0, 0, 0)
            + struct.pack("<9f", 1, 0, 0, 0, 1, 0, 0, 0, 1) + struct.pack("<f", 1) + struct.pack("<i", -1)
            + struct.pack("<Ii", 1, 1))


def text(t):
    return struct.pack("<I", len(t)) + t.encode()


def shader():
    # An effect shader without a material file. Order as in Fallout 4 files (stream 130).
    return (struct.pack("<iIi", -1, 0, -1)
            + struct.pack("<II", 0x80000000, 0x00000010)            # depth test; two sided
            + struct.pack("<4f", 0, 0, 1, 1)                         # uv offset and scale
            + text("textures\\Shared\\Black_d.dds")
            + struct.pack("<I", 3 | 255 << 8)                        # clamp; lighting influence
            + struct.pack("<4f", 1, 1, 0, 0)                         # falloff
            + struct.pack("<4f", 1, 1, 1, 1) + struct.pack("<f", 1)  # base color and scale
            + struct.pack("<f", 100)                                 # soft falloff depth
            + text("") + text("") + text("") + text("") + struct.pack("<f", 1))


def alpha():
    return struct.pack("<iIi", -1, 0, -1) + struct.pack("<HB", 0x10ED, 0)


def main(out):
    blocks = [("NiNode", node()), ("BSTriShape", shape()), ("BSEffectShaderProperty", shader()), ("NiAlphaProperty", alpha())]
    kinds = [k for k, _ in blocks]
    b = b"Gamebryo File Format, Version 20.2.0.7\n" + struct.pack("<IBIII", 0x14020007, 1, 12, len(blocks), 130)
    b += bytes([len(AUTHOR)]) + AUTHOR + b"\x01\0" * 3
    b += struct.pack("<H", len(kinds)) + b"".join(text(k) for k in kinds)
    b += struct.pack("<%dH" % len(kinds), *range(len(kinds))) + struct.pack("<%dI" % len(blocks), *(len(d) for _, d in blocks))
    b += struct.pack("<II", len(STRINGS), max(map(len, STRINGS))) + b"".join(text(s) for s in STRINGS)
    b += struct.pack("<I", 0) + b"".join(d for _, d in blocks) + struct.pack("<Ii", 1, 0)
    open(out, "wb").write(b)


if __name__ == "__main__":
    main(sys.argv[1])
