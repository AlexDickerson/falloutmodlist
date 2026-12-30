"""The parts of reading Fallout4.esm that the site scripts share."""
import mmap
import struct
import zlib

COMMONWEALTH = 0x3C
CELL, STEP = 4096, 128
COMPRESSED = 0x40000
# The game's masters in a fixed order. A form ID with i in its top byte belongs to MASTERS[i]; a plugin
# renumbers that byte to the masters it actually lists.
MASTERS = ("Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm",
           "DLCworkshop03.esm", "DLCNukaWorld.esm")


class Esm:
    def __init__(self, path):
        f = open(path, "rb")
        self.b = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

    def data(self, flags, at, size):
        raw = self.b[at:at + size]
        return zlib.decompress(raw[4:]) if flags & COMPRESSED else raw

    def top_groups(self):
        """(signature, start, end) of every top group."""
        p = 24 + struct.unpack_from("<I", self.b, 4)[0]
        while p < len(self.b):
            size = struct.unpack_from("<I", self.b, p + 4)[0]
            yield bytes(self.b[p + 8:p + 12]), p + 24, p + size
            p += size

    def records(self, p, end, cell=0, skip=None):
        """(signature, form, flags, data offset, size, cell) of every record between p and end."""
        b = self.b
        while p < end:
            sig = bytes(b[p:p + 4])
            size = struct.unpack_from("<I", b, p + 4)[0]
            if sig == b"GRUP":
                label, kind = struct.unpack_from("<Ii", b, p + 8)
                if not (skip and skip(label, kind)):
                    yield from self.records(p + 24, p + size, label if kind in (6, 8, 9) else cell, skip)
                p += size
                continue
            flags, form = struct.unpack_from("<II", b, p + 8)
            yield sig, form, flags, p + 24, size, cell
            p += 24 + size


def fields(data):
    p, big = 0, None
    while p + 6 <= len(data):
        sig, size = data[p:p + 4], struct.unpack_from("<H", data, p + 4)[0]
        p += 6
        if sig == b"XXXX":
            big = struct.unpack_from("<I", data, p)[0]
            p += size
            continue
        if big is not None:
            size, big = big, None
        yield sig, data[p:p + size]
        p += size


def heights(vhgt):
    """33 x 33 heights in game units, south row first."""
    row_start = struct.unpack_from("<f", vhgt)[0]
    grads = struct.unpack_from("1089b", vhgt, 4)
    out = []
    for r in range(33):
        h = row_start
        row = []
        for c in range(33):
            h += grads[r * 33 + c]
            row.append(h * 8)
        row_start += grads[r * 33]
        out.append(row)
    return out


BASE_TYPES = (b"STAT", b"SCOL", b"MSTT", b"TREE", b"FURN", b"CONT", b"DOOR", b"ACTI", b"LIGH", b"FLOR",
              b"TERM", b"MISC")


def text(value):
    return value.rstrip(b"\0").decode("cp1252")


def bases(esm):
    """form -> {edid, type, model, bounds} of everything that can stand in a site."""
    out = {}
    for sig, a, z in esm.top_groups():
        if sig not in BASE_TYPES:
            continue
        for s, form, flags, at, size, _ in esm.records(a, z):
            d = dict(fields(esm.data(flags, at, size)))
            obnd = struct.unpack("<6h", d[b"OBND"]) if b"OBND" in d else (0,) * 6
            out[form] = {"edid": text(d.get(b"EDID", b"")), "type": s.decode(),
                         "model": text(d.get(b"MODL", b"")), "bounds": list(obnd)}
    return out


def world(esm, form=COMMONWEALTH):
    """The records of one worldspace."""
    for sig, a, z in esm.top_groups():
        if sig == b"WRLD":
            yield from esm.records(a, z, skip=lambda label, kind: kind == 1 and label != form)
