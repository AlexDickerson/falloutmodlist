"""What the outfit scripts share. Where the files are comes from the environment, see ../README.md."""
import json
import os
import re
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[1:1] = [str(HERE), str(HERE.parent), str(HERE.parents[1] / "handguard-cuts")]
from ba2 import entries                                                                 # noqa: E402
from nifio import Nif                                                                   # noqa: E402

WORK = Path(os.environ.get("SLEEVES_WORK", ".")).resolve()          # lists, downloads unpacked and meshes made
OUT = WORK / "ready"
DATA = Path(os.environ.get("GAME_DATA", "E:/Games/GOG Galaxy/Games/Fallout 4 GOTY/Data"))
_index = {}


def mesh(path):
    """A mesh of the game or a DLC, by its path under Meshes."""
    if not _index:
        for a in sorted(DATA.glob("Fallout4 - Meshes*.ba2")) + sorted(DATA.glob("DLC*Main.ba2")) + sorted(DATA.glob("cc*Main.ba2")):
            for name, f, off, packed, size in entries(str(a)):
                _index[name.lower().replace("/", "\\")] = (a, off, packed, size)
    hit = _index.get("meshes\\" + path.replace("/", "\\"))
    if not hit:
        return None
    a, off, packed, size = hit
    with open(a, "rb") as f:
        f.seek(off)
        d = f.read(packed or size)
    return zlib.decompress(d) if packed else d


def relative(path):
    """A path as Windows meshes are named, for use on disk."""
    return path.replace("\\", "/")


def read(m, i):
    b = m.blk[i][1]
    sphere = m.av(i) + 4 + 52 + 4
    head = sphere + 16 + 12
    desc, ntri, nv, size = struct.unpack_from("<QIHI", b, head)
    at = head + 18
    v = np.frombuffer(bytes(b[at:at + nv * (desc & 0xF) * 4]), np.uint8).reshape(nv, (desc & 0xF) * 4).copy()
    t = np.frombuffer(bytes(b[at + nv * (desc & 0xF) * 4:at + size]), "<u2").reshape(-1, 3).astype(int)
    return {"desc": desc, "v": v, "t": t, "tail": bytes(b[at + size:]), "flags": struct.unpack_from("<I", b, m.av(i))[0]}


def segments(tail):
    """[(start triangle, count, [(start, count) of subsegments])], shared data [(user, bone, cuts)]"""
    at = 0

    def u(n):
        nonlocal at
        found = list(struct.unpack_from(f"<{n}I", tail, at))
        at += 4 * n
        return found
    nprim, nseg, total = u(3)
    segs = []
    for _ in range(nseg):
        start, count, parent, nsub = u(4)
        segs.append((start // 3, count, [u(4) for _ in range(nsub)]))
    data = []
    if total > nseg:
        u(2)
        u(nseg)
        for _ in range(total):
            user, bone, ncut = u(3)
            data.append((user, bone, u(ncut)))
    return segs, data


def shape_list(m):
    return [(i, m.name(i)) for i, (t, b) in enumerate(m.blk) if t in ("BSSubIndexTriShape", "BSTriShape")]


def shapes(data):
    """(name, hidden, x of the vertices) of every skinned shape."""
    m = Nif(data)
    for i, (t, b) in enumerate(m.blk):
        if t not in ("BSSubIndexTriShape", "BSTriShape"):
            continue
        flags = struct.unpack_from("<I", b, m.av(i))[0]
        q = m.av(i) + 4 + 52 + 4 + 28
        desc, nt, nv, size = struct.unpack_from("<QIHI", b, q)
        step = (desc & 0xF) * 4
        if not nv or (desc >> 54) & 1:          # full precision positions: not in worn meshes
            continue
        v = np.frombuffer(bytes(b[q + 18:q + 18 + nv * step]), np.uint8).reshape(nv, step)
        yield m.name(i), bool(flags & 1), v[:, :2].copy().view("<f2")[:, 0].astype(float)


def sides(data):
    lo = hi = 0.0
    names, pip = [], []
    for name, hidden, x in shapes(data):
        if "pipboy" in name.lower() or "pip-boy" in name.lower():
            pip.append(name)
            continue
        if not hidden and not re.match(r"(?i)base(male|female)|cbbe|.*(hands|skin)", name):
            names.append(name)
            lo, hi = min(lo, float(x.min())), max(hi, float(x.max()))
    return {"left": round(-lo, 1), "right": round(hi, 1), "shapes": names, "pipboy": pip}
