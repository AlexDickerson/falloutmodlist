"""Give an outfit's left arm the sleeve of its right arm, in its first person mesh.

A first person mesh holds only the two arms: the right one in segment 2, the left one in segment 4. The left one is
replaced by the right one mirrored, with the left arm's bones. Skin that only the left side has (it showed under the
short sleeve) and the Pip-Boy's cuff are hidden."""
import re
import struct

import numpy as np

SKIN = re.compile(r"(?i)base(male|female|body)|^mobody|^cbbe")


SHIFTS = []             # how far off the donor's space each added bone was, for the report
ACCESSORY = re.compile(r"(?i)watch|bandage")


class Skip(Exception):
    pass


def shape(nif, i):
    b = nif.blk[i][1]
    sphere = nif.av(i) + 4 + 52 + 4
    head = sphere + 16 + 12
    desc, ntri, nv, size = struct.unpack_from("<QIHI", b, head)
    step, at = (desc & 0xF) * 4, head + 18
    if (desc >> 54) & 1 or nv * step + ntri * 6 > len(b) - at:
        raise Skip("unexpected vertex format")
    size = nv * step + ntri * 6                     # some body exports leave a wrong number in the size field
    v = np.frombuffer(bytes(b[at:at + nv * step]), np.uint8).reshape(nv, step)
    t = np.frombuffer(bytes(b[at + nv * step:at + size]), "<u2").reshape(-1, 3).astype(int)
    return b, sphere, head, at, desc, v, t, bytes(b[at + size:])


def skin_ref(nif, i):
    """The block number of shape i's BSSkin::Instance: the reference right after its bounding sphere."""
    ref, = struct.unpack_from("<i", nif.blk[i][1], nif.av(i) + 4 + 52 + 4 + 16)
    if not 0 <= ref < len(nif.blk) or nif.blk[ref][0] != "BSSkin::Instance":
        raise Skip(f"{nif.name(i)}: no skin found")
    return ref


def skin_of(nif, i):
    """The BSSkin::Instance of shape i and its bone names."""
    ref = skin_ref(nif, i)
    _, bone_data, count = struct.unpack_from("<iiI", nif.blk[ref][1])
    return bone_data, [nif.name(k) for k in struct.unpack_from(f"<{count}i", nif.blk[ref][1], 12)]


def add_bone(nif, i, name, donor):
    """Adds a bone that this skin lacks: its node and bind pose come from another mesh of the same skeleton."""
    data, flags, transform = donor[name]
    ref = skin_ref(nif, i)
    skin = nif.blk[ref][1]
    target, bone_data, count = struct.unpack_from("<iiI", skin)
    node = next((k for k, (kind, _) in enumerate(nif.blk) if kind == "NiNode" and nif.name(k) == name), None)
    if node is None:
        node = len(nif.blk)
        nif.blk.append(["NiNode", bytearray(struct.pack("<iIiI", nif.sid(name), 0, -1, flags) + transform + struct.pack("<iI", -1, 0))])
        root = nif.blk[0][1]
        at = nif.av(0) + 4 + 52 + 4
        n, = struct.unpack_from("<I", root, at)
        root[at + 4 + 4 * n:at + 4 + 4 * n] = struct.pack("<i", node)
        struct.pack_into("<I", root, at, n + 1)
    end = 12 + 4 * count
    nscale, = struct.unpack_from("<I", skin, end)
    scales = bytes(skin[end + 4:])
    if nscale:
        nscale, scales = nscale + 1, scales + struct.pack("<3f", 1, 1, 1)
    nif.blk[ref][1] = bytearray(struct.pack("<iiI", target, bone_data, count + 1)) + skin[12:end] + struct.pack("<i", node) + struct.pack("<I", nscale) + scales
    spheres = nif.blk[bone_data][1]
    n, = struct.unpack_from("<I", spheres)
    assert n == count and len(spheres) == 4 + 68 * n
    # A mesh may keep its vertices in a shifted space (common in mods). The bind pose taken over has to follow: the shift
    # is what the bones that both have differ by.
    shifts = []
    for k, ref2 in enumerate(struct.unpack_from(f"<{count}i", nif.blk[ref][1], 12)[:count]):
        other = donor.get(nif.name(ref2))
        if other:
            mine = np.array(struct.unpack_from("<13f", spheres, 4 + 68 * k + 16))
            theirs = np.array(struct.unpack_from("<13f", other[0], 16))
            rot = theirs[:9].reshape(3, 3)
            if np.abs(mine[:9] - theirs[:9]).max() < 0.05:
                shifts.append(rot.T @ (theirs[9:12] - mine[9:12]))
    if not shifts:
        raise Skip(f"{nif.name(i)}: no bone to place {name} by")
    shift = np.median(shifts, axis=0)
    if np.abs(np.array(shifts) - shift).max() > 1.0:
        raise Skip(f"{nif.name(i)}: its bones don't agree where its vertices are")
    bind = np.array(struct.unpack_from("<13f", data, 16))
    bind[9:12] -= bind[:9].reshape(3, 3) @ shift
    struct.pack_into("<I", spheres, 0, n + 1)
    spheres += data[:16] + struct.pack("<13f", *bind)
    SHIFTS.append(float(np.linalg.norm(shift)))


def arms(nif, i, donor):
    """One shape: left arm = mirrored right arm."""
    b, sphere, head, at, desc, verts, tris, tail = shape(nif, i)
    kind = nif.blk[i][0]
    x = verts[:, :8].copy().view("<f2")[:, 0].astype(float)
    right = tris[(x[tris] > 0).all(axis=1)]
    left = tris[(x[tris] < 0).all(axis=1)]
    if len(tris) - len(right) - len(left) > 4:          # a stray triangle or two at the middle is dropped
        raise Skip(f"{nif.name(i)} has {len(tris) - len(right) - len(left)} triangles across the middle")
    uv, normal, tangent, skinat = ((desc >> s) & 0xF for s in (8, 16, 20, 28))
    normal, tangent, skinat = normal * 4, tangent * 4, skinat * 4
    bone_data, bones = skin_of(nif, i)
    used, new = np.unique(right, return_inverse=True)
    half = verts[used].copy()
    mirrored = half.copy()
    for offset in (1, 7):                       # sign bytes of the half floats: position x, bitangent x
        mirrored[:, offset] ^= 0x80
    for offset in (normal, tangent):            # their x, stored as bytes around 127.5
        mirrored[:, offset] = 255 - mirrored[:, offset]
    weights = half[:, skinat:skinat + 8].copy().view("<f2").astype(float)
    indices = slice(skinat + 8, skinat + 12)
    swap = {}
    for index in np.unique(half[:, indices][weights > 0]):
        name = bones[index]
        other = name.replace("RArm_", "LArm_").replace("RArm", "LArm").replace("RBreast", "LBreast").replace("R_", "L_")
        if other not in bones and "Finger" in other:
            other = "LArm_Hand"
        if other not in bones and other in donor:
            add_bone(nif, i, other, donor)
            bone_data, bones = skin_of(nif, i)
        if other not in bones or (other == name and re.search(r"RArm|RBreast|R_", name)):
            raise Skip(f"{nif.name(i)}: no left bone for {name}")
        swap[int(index)] = bones.index(other)
    for row in mirrored:
        for k in range(indices.start, indices.stop):
            row[k] = swap.get(int(row[k]), 0)
    right = new.reshape(-1, 3)
    out_verts = np.concatenate([half, mirrored])
    out_tris = np.concatenate([right, right[:, ::-1] + len(half)]).astype("<u2")       # mirrored ones wind the other way
    n, total = len(right), len(out_tris)
    if kind == "BSSubIndexTriShape":            # the engine hides an arm by its triangle range: right first
        nprim, nseg, count = struct.unpack_from("<III", tail)
        tail = struct.pack("<III", total, 5, 5) + b"".join(
            struct.pack("<IIII", start * 3, length, 0xFFFFFFFF, 0) for start, length in ((0, 0), (0, 0), (0, n), (n, 0), (n, n)))
    points = out_verts[:, :8].copy().view("<f2")[:, :3].astype(float)
    center = (points.min(0) + points.max(0)) / 2
    struct.pack_into("<4f", b, sphere, *center, np.linalg.norm(points - center, axis=1).max())
    body = out_verts.tobytes() + out_tris.tobytes()
    struct.pack_into("<IHI", b, head + 8, total, len(out_verts), len(body))
    nif.blk[i][1] = b[:at] + body + tail
    spheres = nif.blk[bone_data][1]             # a left bone's culling sphere must cover what the right one's does
    for r, l in swap.items():
        radius = [struct.unpack_from("<f", spheres, 4 + 68 * k + 12)[0] for k in (r, l)]
        struct.pack_into("<f", spheres, 4 + 68 * l + 12, max(radius))


def first_person(nif_class, data, donor):
    """The fixed mesh and what was done to each shape."""
    nif = nif_class(data)
    if nif.out() != data:
        raise Skip("the file does not round trip")
    done = []
    for i, (kind, _) in enumerate(list(nif.blk)):
        if kind not in ("BSSubIndexTriShape", "BSTriShape"):
            continue
        name = nif.name(i)
        if "pipboy" in name.lower():
            nif.hide(lambda n, name=name: n == name)
            done.append(f"hid {name}")
            continue
        *_, verts, tris, _tail = shape(nif, i)
        x = verts[:, :8].copy().view("<f2")[:, 0].astype(float)
        right = x[np.unique(tris[(x[tris] > 0).all(axis=1)])]
        left = x[np.unique(tris[(x[tris] < 0).all(axis=1)])]
        if ACCESSORY.search(name):                      # worn on one wrist on purpose
            done.append(f"kept {name}")
        elif len(right) == 0:                           # skin, or the rolled cuff under the Pip-Boy
            if not SKIN.search(name) and np.abs(left).max() > 36:
                raise Skip(f"asymmetric: {name} is on the left arm only")
            nif.hide(lambda n, name=name: n == name)
            done.append(f"hid {name}")
        elif SKIN.search(name) and len(left) == len(right):
            done.append(f"kept {name}")
        else:
            arms(nif, i, donor)
            done.append(f"mirrored {name}")
    return nif.out(), done
