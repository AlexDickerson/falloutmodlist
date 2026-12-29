"""Smaller copies of the game's grass meshes. The game has no short dry grass, and grass records have no size."""
import struct

import numpy as np

import lod

SHAPES = (b"BSTriShape", b"BSMeshLODTriShape", b"BSSubIndexTriShape")


def block_types(head, count):
    """Type name of every block, from the header that lod.parse returns (it ends before the block sizes)."""
    p = head.index(b"\n") + 1 + 17
    stream = struct.unpack_from("<I", head, p - 4)[0]
    for _ in range(3 + (stream == 130)):
        p += 1 + head[p]
    n = struct.unpack_from("<H", head, p)[0]
    p += 2
    names = []
    for _ in range(n):
        size = struct.unpack_from("<I", head, p)[0]
        names.append(head[p + 4:p + 4 + size])
        p += 4 + size
    return [names[i & 0x7FFF] for i in struct.unpack_from("<%dH" % count, head, p)]


def shrink_shape(block, factor):
    """One Fallout 4 tri shape with its vertices and bounding sphere scaled about the origin."""
    b = bytearray(block)
    extra = struct.unpack_from("<I", b, 4)[0]
    p = 8 + 4 * extra + 4                   # name, extra data list, controller
    p += 4 + 12 + 36 + 4 + 4                # flags, translation, rotation, scale, collision
    sphere = struct.unpack_from("<4f", b, p)
    struct.pack_into("<4f", b, p, *(v * factor for v in sphere))
    p += 16 + 12                            # sphere; skin, shader and alpha references
    desc, _, count, size = struct.unpack_from("<QIHI", b, p)
    p += 18
    if not size:
        raise SystemExit("grass shape without vertex data")
    stride = (desc & 0xF) * 4
    kind = "<f4" if desc >> 44 & 0x400 else "<f2"
    step = np.dtype(kind).itemsize
    for i in range(count):
        at = p + i * stride
        xyz = np.frombuffer(bytes(b[at:at + 3 * step]), kind) * factor
        b[at:at + 3 * step] = xyz.astype(kind).tobytes()
    return bytes(b)


def shrink(data, factor):
    head, blocks, strings, footer = lod.parse_bytes(data)
    types = block_types(head, len(blocks))
    if not any(t in SHAPES for t in types):
        raise SystemExit("no shape to shrink in the grass mesh: %s" % types)
    blocks = [shrink_shape(b, factor) if t in SHAPES else b for b, t in zip(blocks, types)]
    return head + struct.pack("<%dI" % len(blocks), *map(len, blocks)) + strings + b"".join(blocks) + footer
