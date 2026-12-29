"""Lengthen the left sleeve of the male first person fatigues by mirroring the right one. See README.md."""
import argparse
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "handguard-cuts"))
from nifio import Nif                                                                   # noqa: E402

MESH = "Meshes/Armor/ArmyFatigues/FatiguesM1stPerson.nif"
ARCHIVE = "Fallout4 - Meshes.ba2"
SLEEVES, CUFF = "body1stperson:0", "pipboysleeve1stPerson:0"


def extract(archive, name):
    want = name.lower().replace("/", "\\")
    with open(archive, "rb") as f:
        _, _, kind, count, names = struct.unpack("<4sI4sIQ", f.read(24))
        assert kind == b"GNRL"
        records = [struct.unpack("<I4sIIQIII", f.read(36)) for _ in range(count)]
        f.seek(names)
        for r in records:
            found = f.read(struct.unpack("<H", f.read(2))[0]).decode("latin1").lower().replace("/", "\\")
            if found == want:
                f.seek(r[4])
                data = f.read(r[5] or r[6])
                return zlib.decompress(data) if r[5] else data
    raise SystemExit(f"{name} is not in {archive}")


def fix(data):
    nif = Nif(data)
    shape = next(i for i in range(len(nif.blk)) if nif.blk[i][0] == "BSSubIndexTriShape" and nif.name(i) == SLEEVES)
    block = nif.blk[shape][1]
    sphere = nif.av(shape) + 4 + 52 + 4
    skin = struct.unpack_from("<i", block, sphere - 4 + 16 + 4)[0]       # after the sphere: its min/max box, then the skin
    head = sphere + 16 + 12
    desc, ntri, nv, size = struct.unpack_from("<QIHI", block, head)
    step, at = (desc & 0xF) * 4, head + 18
    assert step == 32 and size == nv * step + ntri * 6 and not (desc >> 54) & 1
    verts = np.frombuffer(bytes(block[at:at + nv * step]), np.uint8).reshape(nv, step)
    tris = np.frombuffer(bytes(block[at + nv * step:at + size]), "<u2").reshape(-1, 3).astype(int)
    x = verts[:, :2].view("<f2")[:, 0]

    # The bones of this skin, and the left one for each right one
    skin = next(i for i, (kind, _) in enumerate(nif.blk) if i > shape and kind == "BSSkin::Instance")
    _, bone_data, count = struct.unpack_from("<iiI", nif.blk[skin][1])
    bones = [nif.name(i) for i in struct.unpack_from(f"<{count}i", nif.blk[skin][1], 12)]

    right = tris[(x[tris] > 0).all(axis=1)]
    assert len(right) == 270 and ((x[tris] < 0).all(axis=1)).sum() == ntri - len(right), "not the sleeves expected"
    used, new = np.unique(right, return_inverse=True)
    half = verts[used].copy()
    mirrored = half.copy()
    for offset in (1, 7):                       # sign bytes of the half floats: position x, bitangent x
        mirrored[:, offset] ^= 0x80
    for offset in (12, 16):                     # normal x and tangent x, stored as bytes around 127.5
        mirrored[:, offset] = 255 - mirrored[:, offset]
    weights = half[:, 20:28].copy().view("<f2").astype(float)
    swap = {}
    for index in np.unique(half[:, 28:32][weights > 0]):
        name = bones[index].replace("RArm_", "LArm_")
        if name not in bones and "_Finger" in name:     # the left sleeve has no thumb bone: its little weight goes to the hand
            name = "LArm_Hand"
        assert name != bones[index] and name in bones, f"no left bone for {bones[index]}"
        swap[int(index)] = bones.index(name)
    for row in mirrored:
        for k in range(28, 32):
            row[k] = swap.get(int(row[k]), 0)

    right = new.reshape(-1, 3)
    left = right[:, ::-1] + len(half)           # mirrored triangles wind the other way
    out_verts = np.concatenate([half, mirrored])
    out_tris = np.concatenate([right, left]).astype("<u2")

    # Segments: the engine hides an arm by its triangle range. Right first, as in the original
    tail = bytearray(block[at + size:])
    total = len(out_tris)
    old_left = struct.pack("<II", len(right) * 3, ntri - len(right))
    assert struct.unpack_from("<I", tail)[0] == ntri and tail.count(old_left) == 1, "not the segments expected"
    struct.pack_into("<I", tail, 0, total)
    tail = tail.replace(old_left, struct.pack("<II", len(right) * 3, len(right)))

    points = out_verts[:, :6].copy().view("<f2").astype(float)
    center = (points.min(0) + points.max(0)) / 2
    struct.pack_into("<4f", block, sphere, *center, np.linalg.norm(points - center, axis=1).max())
    body = out_verts.tobytes() + out_tris.tobytes()
    struct.pack_into("<IHI", block, head + 8, total, len(out_verts), len(body))
    nif.blk[shape][1] = block[:at] + body + tail

    # A left bone's culling sphere must cover as much as the right one's now does
    spheres = nif.blk[bone_data][1]
    for r, l in swap.items():
        radius_r, radius_l = (struct.unpack_from("<f", spheres, 4 + 68 * i + 12)[0] for i in (r, l))
        struct.pack_into("<f", spheres, 4 + 68 * l + 12, max(radius_r, radius_l))

    assert nif.hide(lambda name: name == CUFF) == [CUFF]      # the cuff sat under the Pip-Boy
    return nif.out(), verts, tris, out_verts, out_tris


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("data", help="the game's Data folder")
    args.add_argument("--out", default=".")
    args = args.parse_args()
    original = extract(os.path.join(args.data, ARCHIVE), MESH)
    assert Nif(original).out() == original, "nifio does not round trip this file"
    path = os.path.join(args.out, *MESH.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(fix(original)[0])
    print("wrote", path)
