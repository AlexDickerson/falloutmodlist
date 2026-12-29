"""Lengthen the rolled-up LEFT sleeve of the male third person army fatigues by mirroring the right arm.

python sleeve_third.py "<game>/Data" --out <folder>

In Body:0 the right arm is one segment (shoulder to wrist, five subsegments), and the left arm another (four, the last
of them in slot 160, stopping short of the wrist). The left segment is replaced by the mirrored right one, with the left
side's bones and cut offsets; the forearm offsets come from the hidden shape pipboyArm. The three shapes that drew the
bare left forearm and rolled cuff are hidden."""
import argparse
import hashlib
import os
import struct
import sys

import numpy as np

sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "handguard-cuts"))
from nifio import Nif                                                                   # noqa: E402
from sleeve import ARCHIVE, extract                                                       # noqa: E402

MESH = "Meshes/Armor/ArmyFatigues/FatiguesM.nif"
HIDE = ["pipboysleeve:0", "pipboyArm:0", "BaseMaleBody_Fitted:0"]
RIGHT, TORSO, LEFT = 2, 3, 4        # segments of Body:0


def read(nif, i):
    b = nif.blk[i][1]
    sphere = nif.av(i) + 4 + 52 + 4
    head = sphere + 16 + 12
    desc, ntri, nv, size = struct.unpack_from("<QIHI", b, head)
    at = head + 18
    assert (desc & 0xF) * 4 == 32 and size == nv * 32 + ntri * 6
    v = np.frombuffer(bytes(b[at:at + nv * 32]), np.uint8).reshape(nv, 32).copy()
    t = np.frombuffer(bytes(b[at + nv * 32:at + size]), "<u2").reshape(-1, 3).astype(int)
    return sphere, head, at, v, t, bytes(b[at + size:])


def parse(tail):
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
        segs.append({"start": start, "count": count, "parent": parent, "subs": [u(4) for _ in range(nsub)]})
    assert total > nseg
    u(2)
    starts = u(nseg)
    data = []
    for _ in range(total):
        user, bone, ncut = u(3)
        data.append((user, bone, u(ncut)))          # cut offsets kept as their raw bits
    return nprim, segs, starts, data, tail[at:]     # the rest is the name of the .ssf


def build(nprim, segs, data, rest):
    total = len(segs) + sum(len(s["subs"]) for s in segs)
    starts, n = [], 0
    for s in segs:
        starts.append(n)
        for sub in s["subs"]:
            sub[2] = n                              # where its segment is in the shared list
        n += 1 + len(s["subs"])
    out = struct.pack("<III", nprim, len(segs), total)
    for s in segs:
        out += struct.pack("<IIII", s["start"], s["count"], s["parent"], len(s["subs"]))
        out += b"".join(struct.pack("<4I", *sub) for sub in s["subs"])
    out += struct.pack(f"<II{len(segs)}I", len(segs), total, *starts)
    out += b"".join(struct.pack(f"<III{len(cuts)}I", user, bone, len(cuts), *cuts) for user, bone, cuts in data)
    return out + rest


def fix(original):
    nif = Nif(original)
    shape = next(i for i in range(len(nif.blk)) if nif.name(i) == "Body:0")
    sphere, head, at, verts, tris, tail = read(nif, shape)
    nprim, segs, starts, data, rest = parse(tail)
    assert build(nprim, [dict(s, subs=[list(x) for x in s["subs"]]) for s in segs], data, rest) == tail, "segment data does not round trip"
    skin = next(i for i, (kind, _) in enumerate(nif.blk) if i > shape and kind == "BSSkin::Instance")
    _, bone_data, count = struct.unpack_from("<iiI", nif.blk[skin][1])
    bones = [nif.name(i) for i in struct.unpack_from(f"<{count}i", nif.blk[skin][1], 12)]
    pos = verts[:, :6].copy().view("<f2").astype(float)

    part = lambda k: tris[segs[k]["start"] // 3:segs[k]["start"] // 3 + segs[k]["count"]]
    right, old_left, torso = part(RIGHT), part(LEFT), part(TORSO)
    assert len(right) == 270 and len(old_left) == 189 and len(segs[RIGHT]["subs"]) == 5 and len(segs[LEFT]["subs"]) == 4

    used = np.unique(right)
    mirrored = verts[used].copy()
    for offset in (1, 7):                           # sign bytes of the half floats: position x, bitangent x
        mirrored[:, offset] ^= 0x80
    for offset in (12, 16):                         # normal x and tangent x
        mirrored[:, offset] = 255 - mirrored[:, offset]

    # Bones: the left one for each right one
    weights = verts[used][:, 20:28].copy().view("<f2").astype(float)
    swap = {}
    for index in np.unique(verts[used][:, 28:32][weights > 0]):
        name = bones[index]
        other = name.replace("RArm_", "LArm_").replace("RBreast", "LBreast").replace("R_Rib", "L_Rib")
        if other not in bones and "_Finger" in other:
            other = "LArm_Hand"
        assert other in bones, f"no left bone for {name}"
        swap[int(index)] = bones.index(other)
    for row in mirrored:
        for k in range(28, 32):
            row[k] = swap.get(int(row[k]), int(row[k]) if int(row[k]) < len(bones) else 0)

    # The shoulder seam: where the mirrored arm meets the torso, take the left vertex exactly (all but its UV)
    at_torso = {tuple(np.round(pos[i], 2)) for i in np.unique(torso)}
    seam_right = [n for n, i in enumerate(used) if tuple(np.round(pos[i], 2)) in at_torso]
    seam_left = [i for i in np.unique(old_left) if tuple(np.round(pos[i], 2)) in at_torso]
    far = 0
    for n in seam_right:
        dist = [np.linalg.norm(pos[i] - pos[used[n]] * (-1, 1, 1)) for i in seam_left]
        best = seam_left[int(np.argmin(dist))]
        far = max(far, min(dist))
        uv = mirrored[n, 8:12].copy()
        mirrored[n] = verts[best]
        mirrored[n, 8:12] = uv
    assert far < 0.6, f"the shoulders don't match: {far}"

    remap = np.full(len(verts), -1)
    remap[used] = np.arange(len(used))
    new_left = remap[right][:, ::-1] + len(verts)   # mirrored triangles wind the other way
    nt = sum(segs[k]["count"] for k in range(len(segs))) - len(old_left) + len(new_left)
    pieces = [new_left if k == LEFT else part(k) for k in range(len(segs))]
    all_tris = np.concatenate(pieces)
    all_verts = np.concatenate([verts, mirrored])
    keep = np.unique(all_tris)                      # drop the old left arm's vertices
    index = np.full(len(all_verts), -1)
    index[keep] = np.arange(len(keep))
    all_verts, all_tris = all_verts[keep], index[all_tris].astype("<u2")
    assert len(all_tris) == nt

    # Segments
    pipboy = next(i for i in range(len(nif.blk)) if nif.name(i) == "pipboyArm:0")
    forearm = parse(read(nif, pipboy)[5])[3][-1]    # slot 60: the left forearm's bone and cut offsets
    first = 1 + sum(1 + len(s["subs"]) for s in segs[:LEFT])
    old = data[first:first + 4]
    assert [d[0] for d in old] == [1, 2, 3, 160] and old[2][1] == forearm[1]
    # (slot list: segment entry, then its subsegments)
    data = data[:first] + [old[0], old[1], old[2], (4, forearm[1], forearm[2]), (5, forearm[1], [])] + data[first + 4:]
    base = segs[LEFT]["start"]
    segs[LEFT]["count"] = len(new_left)
    segs[LEFT]["subs"] = [[base + s[0] - segs[RIGHT]["start"], s[1], 0, s[3]] for s in segs[RIGHT]["subs"]]
    shift = 3 * (len(new_left) - len(old_left))
    for s in segs[LEFT + 1:]:
        s["start"] += shift
        for sub in s["subs"]:
            sub[0] += shift

    b = nif.blk[shape][1]
    p = all_verts[:, :6].copy().view("<f2").astype(float)
    center = (p.min(0) + p.max(0)) / 2
    struct.pack_into("<4f", b, sphere, *center, np.linalg.norm(p - center, axis=1).max())
    body = all_verts.tobytes() + all_tris.tobytes()
    struct.pack_into("<IHI", b, head + 8, nt, len(all_verts), len(body))
    nif.blk[shape][1] = b[:at] + body + build(nt, segs, data, rest)

    spheres = nif.blk[bone_data][1]
    for r, l in swap.items():
        if r != l:
            radius = [struct.unpack_from("<f", spheres, 4 + 68 * i + 12)[0] for i in (r, l)]
            struct.pack_into("<f", spheres, 4 + 68 * l + 12, max(radius))

    assert sorted(nif.hide(lambda name: name in HIDE)) == sorted(HIDE)
    return nif.out()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("data", help="the game's Data folder")
    args.add_argument("--out", default=".")
    args = args.parse_args()
    original = extract(os.path.join(args.data, ARCHIVE), MESH)
    assert Nif(original).out() == original, "nifio does not round trip this file"
    path = os.path.join(args.out, *MESH.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    result = fix(original)
    with open(path, "wb") as f:
        f.write(result)
    print("wrote", path, len(result), "md5", hashlib.md5(result).hexdigest())
