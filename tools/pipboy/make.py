"""Build IronManNoPipboy.esp: the player's Pip-Boy stays equipped but has no model. See README.md."""
import argparse
import os
import struct
import zlib

NAME = "IronManNoPipboy.esp"
ARMA = 0x0001ED3D                                       # PipboyAA, used only by the Pip-Boy (00021B3B)
MODELS = {"MOD2", "MO2T", "MOD4", "MO4T"}              # third person and first person


def subrecords(data):
    i = 0
    while i < len(data):
        tag, size = struct.unpack_from("<4sH", data, i)
        yield tag.decode("ascii"), data[i + 6:i + 6 + size]
        i += 6 + size


def find(master, group, form):
    """The data of one record of a top-level group."""
    with open(master, "rb") as f:
        f.seek(struct.unpack_from("<I", f.read(24), 4)[0], 1)
        while len(header := f.read(24)) == 24:
            size = struct.unpack_from("<I", header, 4)[0] - 24
            if header[8:12] != group:
                f.seek(size, 1)
                continue
            end = f.tell() + size
            while f.tell() < end:
                _, size, flags, found = struct.unpack_from("<4sIII", f.read(24))
                data = f.read(size)
                if found == form:
                    return zlib.decompress(data[4:]) if flags & 0x40000 else data
    raise SystemExit(f"{form:08X} is not in {master}")


def sub(tag, data):
    return tag.encode("ascii") + struct.pack("<H", len(data)) + data


def record(tag, form, data, flags=0):
    return struct.pack("<4sIIIIHH", tag, len(data), flags, form, 0, 131, 0) + data


def build(master):
    armor = b"".join(sub(t, d) for t, d in subrecords(find(master, b"ARMA", ARMA)) if t not in MODELS)
    armor = record(b"ARMA", ARMA, armor)
    head = sub("HEDR", struct.pack("<fII", 1.0, 2, 0x800)) + sub("CNAM", b"AlexDickerson\0")
    head += sub("MAST", b"Fallout4.esm\0") + sub("DATA", bytes(8))
    group = struct.pack("<4sI4siII", b"GRUP", 24 + len(armor), b"ARMA", 0, 0, 0) + armor
    return record(b"TES4", 0, head, 0x200) + group     # 0x200: light


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("master", help="Fallout4.esm")
    args.add_argument("--out", default=".")
    args = args.parse_args()
    path = os.path.join(args.out, NAME)
    with open(path, "wb") as f:
        f.write(build(args.master))
    print("wrote", path)
