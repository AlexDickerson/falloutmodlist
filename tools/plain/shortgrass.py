"""Copies of the game's grass: smaller meshes, since grass records have no size, and the game's own dry color,
since mod lists repaint the originals."""
import struct
import zlib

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


def renamed(strings, old, new):
    """A NIF's string table with one string swapped. Layout: count, longest, the strings, then the groups."""
    count = struct.unpack_from("<I", strings)[0]
    p, out, found = 8, [], False
    for _ in range(count):
        size = struct.unpack_from("<I", strings, p)[0]
        value = strings[p + 4:p + 4 + size]
        p += 4 + size
        if value.lower() == old.lower():
            value, found = new, True
        out.append(value)
    if not found:
        raise SystemExit("the grass mesh has no %s" % old.decode())
    return (struct.pack("<II", count, max(map(len, out))) + b"".join(struct.pack("<I", len(v)) + v for v in out)
            + strings[p:])


def material_of(data):
    """The material a mesh names, as spelled in it."""
    strings = lod.parse_bytes(data)[2]
    p = 8
    for _ in range(struct.unpack_from("<I", strings)[0]):
        size = struct.unpack_from("<I", strings, p)[0]
        value = strings[p + 4:p + 4 + size]
        p += 4 + size
        if value.lower().endswith(b".bgsm"):
            name = value.decode("cp1252")
            return name[name.lower().index("materials\\"):]
    raise SystemExit("the grass mesh names no material")


def texture_of(bgsm):
    """The color texture a material names, as spelled in it: the first path ending in _d.dds."""
    end = bgsm.lower().find(b"_d.dds\0")
    for at in range(end - 4, -1, -1):
        size = struct.unpack_from("<I", bgsm, at)[0]
        if at + 4 + size == end + 7:
            return bgsm[at + 4:end + 6].decode("cp1252")
    raise SystemExit("the material names no color texture")


def repoint(bgsm, old, new):
    """A material with one texture path swapped. Paths are a length, then the text and a closing zero."""
    was = struct.pack("<I", len(old) + 1) + old.encode() + b"\0"
    at = bgsm.lower().find(was.lower())
    if at < 0:
        raise SystemExit("the grass material has no %s" % old)
    return bgsm[:at] + struct.pack("<I", len(new) + 1) + new.encode() + b"\0" + bgsm[at + len(was):]


def texture(archives, name):
    """The DDS file of one texture, put back together from the game's texture archives."""
    for archive in archives:
        with open(archive, "rb") as f:
            _, _, _, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
            entries = []
            for _ in range(count):
                head = struct.unpack("<I4sIBBHHHBBH", f.read(24))
                entries.append((head, [struct.unpack("<QIIHHI", f.read(24)) for _ in range(head[4])]))
            f.seek(names_at)
            for head, chunks in entries:
                entry = f.read(struct.unpack("<H", f.read(2))[0]).decode("cp1252").lower().replace("/", "\\")
                if entry != name.lower():
                    continue
                height, width, mips, form = head[6], head[7], head[8], head[9]
                fourcc = {71: b"DXT1", 74: b"DXT3", 77: b"DXT5", 83: b"ATI2"}.get(form)
                if not fourcc:
                    raise SystemExit("%s has format %d, which is not handled" % (name, form))
                body = b""
                for at, packed, size, _, _, _ in chunks:
                    f.seek(at)
                    body += zlib.decompress(f.read(packed)) if packed else f.read(size)
                top = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * (8 if form == 71 else 16)
                return (b"DDS " + struct.pack("<7I44x", 124, 0xA1007, height, width, top, 0, mips)
                        + struct.pack("<2I4s5I", 32, 4, fourcc, 0, 0, 0, 0, 0)
                        + struct.pack("<5I", 0x401008, 0, 0, 0, 0) + body)
    raise SystemExit("%s is in none of the texture archives" % name)


def tint(dds, factors):
    """A DXT1 or DXT5 texture with its colors multiplied: only the two end colors of each block change."""
    fourcc = dds[84:88]
    if fourcc not in (b"DXT1", b"DXT5"):
        raise SystemExit("cannot tint a %s texture" % fourcc.decode())
    size = 8 if fourcc == b"DXT1" else 16
    body = np.frombuffer(dds[128:], "u1").reshape(-1, size).copy()
    color = body[:, size - 8:]
    ends = color[:, :4].copy().view("<u2").astype(int)
    new = np.zeros_like(ends)
    for shift, top, factor in zip((11, 5, 0), (31, 63, 31), factors):
        new |= np.clip(np.round((ends >> shift & top) * factor), 0, top).astype(int) << shift
    if fourcc == b"DXT1":
        # Which end color is larger says whether a block has clear pixels, so that must stay as it was.
        index = color[:, 4:].copy().view("<u4")[:, 0]
        solid = ends[:, 0] > ends[:, 1]
        flip = np.where(solid, new[:, 0] < new[:, 1], new[:, 0] > new[:, 1])
        new[flip] = new[flip][:, ::-1]
        high = index >> 1 & 0x55555555
        swapped = np.where(solid, index ^ 0x55555555, index ^ (~high & 0x55555555))
        index = np.where(flip, swapped, index)
        index = np.where(solid & (new[:, 0] == new[:, 1]), 0, index)
        color[:, 4:] = index.astype("<u4").reshape(-1, 1).view("u1")
    color[:, :4] = new.astype("<u2").view("u1")
    return dds[:128] + body.tobytes()


def shrink(data, factor, material=None):
    """The mesh at `factor` of its size; `material` = (old, new) also swaps the material it names."""
    head, blocks, strings, footer = lod.parse_bytes(data)
    types = block_types(head, len(blocks))
    if not any(t in SHAPES for t in types):
        raise SystemExit("no shape to shrink in the grass mesh: %s" % types)
    if material:
        strings = renamed(strings, material[0].encode(), material[1].encode())
    blocks = [shrink_shape(b, factor) if t in SHAPES else b for b, t in zip(blocks, types)]
    return head + struct.pack("<%dI" % len(blocks), *map(len, blocks)) + strings + b"".join(blocks) + footer
