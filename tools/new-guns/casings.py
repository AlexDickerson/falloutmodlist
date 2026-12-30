"""A light or laser device whose model is only a casing: builds a copy of the model that holds what the author's
"On" parts would add, so that fitting the device is enough.

The game doesn't fit a part's includes when the part is attached, so the light has to be in the casing's own model.
An "On" model is a light (one add-on node) or a laser (a beam and a dot); it goes to the casing's connect point of
the same name. The models made here are the authors' own parts put together and are not for the repo.
"""
import glob
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "handguard-cuts"))
from nifio import Nif  # noqa: E402

NODES = ("NiNode", "NiBillboardNode", "BSValueNode")


def asset(plugin, path):
    """The bytes of meshes\\<path>: a loose file beside the plugin, or from its Main archive."""
    folder = os.path.dirname(os.path.abspath(plugin))
    want = ("meshes\\" + path).replace("/", "\\").lower()
    loose = os.path.join(folder, *want.split("\\"))
    if os.path.isfile(loose):
        with open(loose, "rb") as f:
            return f.read()
    for archive in glob.glob(os.path.join(glob.escape(folder), "*.ba2")):
        if "main" not in os.path.basename(archive).lower():
            continue
        with open(archive, "rb") as f:
            count, names = struct.unpack("<12xIQ", f.read(24))
            records = [struct.unpack("<I4sIIQIII", f.read(36)) for _ in range(count)]
            f.seek(names)
            for r in records:
                name = f.read(struct.unpack("<H", f.read(2))[0]).decode("cp1252")
                if name.replace("/", "\\").lower() == want:
                    f.seek(r[4])
                    data = f.read(r[5] or r[6])
                    return zlib.decompress(data) if r[5] else data
    raise SystemExit(f"{want}: not found beside {plugin}")


def matrix(q):
    w, x, y, z = q
    return (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))


def children_at(nif, i):
    """Where a node's child count is."""
    return nif.av(i) + 4 + 52 + 4


def adopt(nif, parent, child):
    d = nif.blk[parent][1]
    at = children_at(nif, parent)
    count = struct.unpack_from("<I", d, at)[0]
    struct.pack_into("<I", d, at, count + 1)
    end = at + 4 + 4 * count
    nif.blk[parent][1] = d[:end] + struct.pack("<i", child) + d[end:]


def copy(into, src, i, done):
    """Copies block i of src and everything it points at into another model. Returns its number there."""
    if i < 0:
        return -1
    if i in done:
        return done[i]
    kind, data = src.blk[i][0], bytearray(src.blk[i][1])
    done[i] = number = len(into.blk)
    into.blk.append([kind, data])

    def ref(at):
        struct.pack_into("<i", data, at, copy(into, src, struct.unpack_from("<i", data, at)[0], done))

    def name():
        old = struct.unpack_from("<i", data)[0]
        struct.pack_into("<i", data, 0, into.sid(src.str[old].decode("latin1")) if old >= 0 else -1)

    if kind in NODES or kind == "BSTriShape":
        name()
        assert struct.unpack_from("<I", data, 4)[0] == 0 or i == 0, f"{kind}: extra data"
        av = src.av(i)
        ref(av - 4)                     # controller
        ref(av + 4 + 52)                # collision
        if kind == "BSTriShape":
            for k in range(3):          # skin, shader, alpha
                ref(av + 4 + 52 + 4 + 16 + 4 * k)
        else:
            at = av + 4 + 52 + 4
            for k in range(struct.unpack_from("<I", data, at)[0]):
                ref(at + 4 + 4 * k)
    elif kind in ("BSEffectShaderProperty", "NiAlphaProperty"):
        name()
        assert struct.unpack_from("<I", data, 4)[0] == 0, f"{kind}: extra data"
        ref(8)                          # controller
    elif kind == "BSEffectShaderPropertyFloatController":
        ref(0)                          # next controller
        ref(22)                         # target
        ref(26)                         # interpolator
    elif kind == "NiFloatInterpolator":
        ref(4)
    else:
        assert kind == "NiFloatData", kind
    return number


def flags(nif):
    """The flags the root carries. Some models hold a second block nothing points at."""
    d = nif.blk[0][1]
    for i in struct.unpack_from(f"<{struct.unpack_from('<I', d, 4)[0]}i", d, 8):
        if nif.blk[i][0] == "BSXFlags":
            return nif.blk[i][1]
    return None


def combine(casing, parts):
    """casing: the device's model. parts: the models of its "On" parts. Returns the model with them in it."""
    nif = Nif(casing)
    points = {name: (bone, q, place, scale) for bone, name, q, place, scale in nif.parents()}
    for data in parts:
        part = Nif(data)
        i, = part.find("BSConnectPoint::Children")
        block = bytes(part.blk[i][1])
        length = struct.unpack_from("<I", block, 9)[0]
        point = "P-" + block[13:13 + length].decode("latin1")[2:]
        bone, q, place, scale = points[point]
        assert not bone, f"{point} hangs on the bone {bone}"
        # a node of its own at the connect point, holding what the part's root holds
        node = struct.pack("<iIiI3f9ffiI", nif.sid(point[2:] + "On"), 0, -1, 0xE, *place, *matrix(q), scale, -1, 0)
        number = len(nif.blk)
        nif.blk.append(["NiNode", bytearray(node)])
        adopt(nif, 0, number)
        done = {}
        for child in part.kids(0):
            if child >= 0:
                adopt(nif, number, copy(nif, part, child, done))
        # what the game needs told about the model: animated, has add-on nodes
        mine, theirs = flags(nif), flags(part)
        if mine is None:
            # the model has the block but its root doesn't list it
            i = nif.find("BSXFlags")[0]
            d, mine = nif.blk[0][1], nif.blk[i][1]
            end = 8 + 4 * struct.unpack_from("<I", d, 4)[0]
            nif.blk[0][1] = d[:4] + struct.pack("<I", (end - 8) // 4 + 1) + d[8:end] + struct.pack("<i", i) + d[end:]
        struct.pack_into("<I", mine, 4, struct.unpack_from("<I", mine, 4)[0] | struct.unpack_from("<I", theirs, 4)[0] & 0x11)
    return nif.out()
