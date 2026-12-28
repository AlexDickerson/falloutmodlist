"""Builds the meshes from the player's own files and recipe.json, and checks each split against its original.

    python -B build.py --out <mod folder>"""
import argparse
import hashlib
import json
import os
import struct

import numpy as np

import common
from nifio import Nif

HERE = os.path.dirname(os.path.abspath(__file__))


def shapes(nif):
    return [i for i, (kind, _) in enumerate(nif.blk) if kind in ("BSSubIndexTriShape", "BSTriShape")]


def layout(nif, i):
    d = nif.blk[i][1]
    sphere = nif.av(i) + 4 + 52 + 4
    p = sphere + 16 + 12
    desc, ntri, nv, size = struct.unpack_from("<QIHI", d, p)
    step = (desc & 0xF) * 4
    at = p + 18
    assert size == nv * step + ntri * 6 and not (desc >> 54) & 1       # half-float positions
    return d, sphere, p, ntri, nv, step, at


def arrays(nif, i):
    d, _, _, ntri, nv, step, at = layout(nif, i)
    verts = np.frombuffer(bytes(d[at:at + nv * step]), np.uint8).reshape(nv, step)
    tris = np.frombuffer(bytes(d[at + nv * step:at + nv * step + 6 * ntri]), "<u2").reshape(-1, 3).astype(int)
    return verts, tris


def positions(verts):
    return verts[:, :6].view("<f2").astype(float).reshape(-1, 3)


def hidden(nif, i):
    return struct.unpack_from("<I", nif.blk[i][1], nif.av(i))[0] & 1


def pieces(nif, i):
    """connected pieces after welding vertices by position, largest first"""
    verts, tris = arrays(nif, i)
    _, w = np.unique(np.round(positions(verts) / 0.002).astype(np.int64), axis=0, return_inverse=True)
    w = w.reshape(-1)
    par = list(range(w.max() + 1))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    t = w[tris]
    for a, b, c in t.tolist():
        ra = f(a)
        par[f(b)] = ra
        par[f(c)] = ra
    groups = {}
    for n, a in enumerate(t[:, 0].tolist()):
        groups.setdefault(f(a), []).append(n)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


def keep(nif, i, wanted):
    """leaves only these triangles in the shape; unused vertices go too"""
    d, sphere, p, ntri, nv, step, at = layout(nif, i)
    verts, tris = arrays(nif, i)
    tail = bytearray(d[at + nv * step + 6 * ntri:])
    t = tris[wanted]
    used, new = np.unique(t, return_inverse=True)
    v = verts[used]
    out = v.tobytes() + new.reshape(-1, 3).astype("<u2").tobytes()
    if nif.blk[i][0] == "BSSubIndexTriShape":
        # segment table: count, segments, total, then (start, count, parent, subsegments) each
        total, nseg, ntot = struct.unpack_from("<III", tail, 0)
        assert total == ntri and nseg == ntot and len(tail) == 12 + 16 * nseg
        struct.pack_into("<I", tail, 0, len(t))
        for k in range(nseg):
            _, count, _, sub = struct.unpack_from("<IIiI", tail, 12 + 16 * k)
            assert sub == 0 and count in (0, ntri)          # one filled segment
            if count:
                struct.pack_into("<I", tail, 12 + 16 * k + 4, len(t))
    else:
        assert not tail
    new_d = bytearray(d[:p]) + struct.pack("<QIHI", struct.unpack_from("<Q", d, p)[0], len(t), len(used), len(out)) + out + tail
    pts = positions(v)
    centre = (pts.min(0) + pts.max(0)) / 2
    struct.pack_into("<4f", new_d, sphere, *centre, float(np.linalg.norm(pts - centre, axis=1).max()))
    nif.blk[i][1] = new_d


def set_points(nif, points):
    """replaces the offered connect points"""
    i, = nif.find("BSConnectPoint::Parents")
    d = nif.blk[i][1]
    out = bytearray(d[:4]) + struct.pack("<I", len(points))
    for bone, name, q, pos, scale in points:
        for x in (bone, name):
            x = x.encode("latin1")
            out += struct.pack("<I", len(x)) + x
        out += struct.pack("<8f", *q, *pos, scale)
    nif.blk[i][1] = out


def source(cut):
    path, _ = common.loose(cut["source"]["file"])
    data = open(path, "rb").read()
    if hashlib.sha256(data).hexdigest() != cut["source"]["sha256"]:
        raise SystemExit(f"{cut['name']}: {cut['source']['file']} is another version; run make_recipe.py and check the cuts")
    return data


def recipe():
    return json.load(open(os.path.join(HERE, "recipe.json")))


def corners(nif):
    out = []
    for i in shapes(nif):
        if not hidden(nif, i):
            verts, tris = arrays(nif, i)
            out += [bytes(verts[t].tobytes()) for t in tris]
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    r = recipe()
    moved = set(r["handguard_points"])
    for cut in r["cuts"]:
        data = source(cut)
        built = {}
        for side, out in cut["out"].items():
            nif = Nif(data)
            left = 0
            for i, shape in zip(shapes(nif), cut["shapes"], strict=True):
                assert nif.name(i) == shape["name"] and layout(nif, i)[3] == shape["triangles"]
                guard = {t for lo, hi in shape["handguard"] for t in range(lo, hi + 1)}
                wanted = [t for t in range(shape["triangles"]) if (t in guard) == (side == "handguard")]
                if not wanted:                  # nothing of this shape on this side: hidden, so no block has to be taken out
                    o = nif.av(i)
                    struct.pack_into("<I", nif.blk[i][1], o, struct.unpack_from("<I", nif.blk[i][1], o)[0] | 1)
                    continue
                left += len(wanted)
                if len(wanted) < shape["triangles"]:
                    keep(nif, i, wanted)
            points = nif.parents()
            if side == "barrel":
                points = [p for p in points if p[1] not in moved] + [("", "P-" + r["socket"], (1, 0, 0, 0), (0, 0, 0), 1.0)]
            else:
                points = [p for p in points if p[1] in moved]
                nif.set_child("C-" + r["socket"])
            set_points(nif, points)
            path = os.path.join(a.out, *out.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            built[side] = nif.out()
            open(path, "wb").write(built[side])
            print(cut["name"], side, left, "triangles,", [p[1] for p in points])
        if cut["kind"] == "barrel":        # every triangle of the original is in exactly one of the two parts
            assert sorted(t for b in built.values() for t in corners(Nif(b))) == corners(Nif(data)), cut["name"]
            print(cut["name"], "split is complete")


if __name__ == "__main__":
    main()
