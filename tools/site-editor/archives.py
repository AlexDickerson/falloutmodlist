"""Read files out of the game's BA2 archives: general files as they are, textures put back together as DDS."""
import glob
import os
import struct
import zlib

# DXGI format -> (FourCC, or None for a DX10 header; bytes per 4x4 block, or per pixel when not compressed)
FORMATS = {71: (b"DXT1", 8), 72: (None, 8), 74: (b"DXT3", 16), 75: (None, 16), 77: (b"DXT5", 16), 78: (None, 16),
           80: (b"ATI1", 8), 83: (b"ATI2", 16), 84: (b"BC5S", 16), 98: (None, 16), 99: (None, 16),
           87: (None, 4), 91: (None, 4), 28: (None, 4), 29: (None, 4), 61: (None, 1)}
UNCOMPRESSED = (87, 91, 28, 29, 61)


def key(path):
    return path.lower().replace("/", "\\").strip("\\")


class Archives:
    def __init__(self, data):
        self.files = {}
        # Base game first, then the DLC, so that a later archive wins.
        names = sorted(glob.glob(os.path.join(glob.escape(data), "*.ba2")),
                       key=lambda p: (not os.path.basename(p).startswith("Fallout4 -"), p.lower()))
        for archive in names:
            if os.path.basename(archive).startswith(("cc", "Fallout4 - Voices")) or "Voices" in archive:
                continue
            self.index(archive)

    def index(self, archive):
        with open(archive, "rb") as f:
            magic, _, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
            if magic != b"BTDX":
                return
            entries = []
            for _ in range(count):
                if kind == b"GNRL":
                    e = struct.unpack("<I4sIIQII", f.read(32))
                    f.read(4)
                    entries.append(("g", e[4], e[5], e[6]))
                else:
                    e = struct.unpack("<I4sIBBHHHBBH", f.read(24))
                    chunks = [struct.unpack("<QIIHHI", f.read(24))[:3] for _ in range(e[4])]
                    entries.append(("t", e[6], e[7], e[8], e[9], e[10], chunks))
            f.seek(names_at)
            for entry in entries:
                name = f.read(struct.unpack("<H", f.read(2))[0]).decode("cp1252")
                self.files[key(name)] = (archive, entry)

    def __contains__(self, name):
        return key(name) in self.files

    def read(self, name, max_size=None):
        """The file's bytes. A texture can be cut down to mips no larger than `max_size`."""
        archive, entry = self.files[key(name)]
        with open(archive, "rb") as f:
            if entry[0] == "g":
                _, at, packed, size = entry
                f.seek(at)
                data = f.read(packed or size)
                return zlib.decompress(data) if packed else data
            _, height, width, mips, form, flags, chunks = entry
            body = b""
            for at, packed, size in chunks:
                f.seek(at)
                body += zlib.decompress(f.read(packed)) if packed else f.read(size)
        return dds(body, width, height, mips, form, max_size, cube=bool(flags & 1))


def level_size(width, height, form):
    block = FORMATS[form][1]
    if form in UNCOMPRESSED:
        return width * height * block
    return max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * block


def dds(body, width, height, mips, form, max_size=None, cube=False):
    if form not in FORMATS:
        raise ValueError("texture format %d is not handled" % form)
    fourcc = FORMATS[form][0]
    skip = 0
    while max_size and not cube and mips > 1 and max(width, height) > max_size:
        skip += level_size(width, height, form)
        width, height, mips = max(1, width // 2), max(1, height // 2), mips - 1
    body = body[skip:]
    head = b"DDS " + struct.pack("<7I44x", 124, 0xA1007, height, width, level_size(width, height, form), 0, mips)
    head += struct.pack("<2I4s5I", 32, 4, fourcc or b"DX10", 0, 0, 0, 0, 0)
    head += struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    if not fourcc:
        head += struct.pack("<5I", form, 3, 0, 1, 0)
    return head + body
