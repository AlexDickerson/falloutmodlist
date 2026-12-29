"""Third person: the left arm of an outfit gets the right arm's sleeve.

A third person mesh is a whole body cut into seven segments: the right arm is segment 2, the left one segment 4. In every
shape that has a right arm, segment 4 becomes segment 2 mirrored. The left arm keeps its own list of pieces (the shared
data with bones and cut offsets); what the right arm has beyond that joins the last one, and the piece that the Pip-Boy
hides stops being one."""
import re
import struct

import numpy as np

from lib import Nif, segments
from sleeve_third import build, parse
from sleeves import ACCESSORY, SKIN, Skip, add_bone, shape, skin_of

RIGHT, TORSO, LEFT = 2, 3, 4
PIPBOY_PIECES = {60, 160}


def arm(nif, i, donor, parts):
    b, sphere, head, at, desc, verts, tris, tail = shape(nif, i)
    nprim, segs, starts, data, rest = parts
    normal, tangent, skinat = (((desc >> s) & 0xF) * 4 for s in (16, 20, 28))
    bone_data, bones = skin_of(nif, i)
    pos = verts[:, :8].copy().view("<f2")[:, :3].astype(float)
    piece = lambda k: tris[segs[k]["start"] // 3:segs[k]["start"] // 3 + segs[k]["count"]]
    right, old_left, torso = piece(RIGHT), piece(LEFT), piece(TORSO)
    if np.median(pos[np.unique(right)][:, 0]) <= 0:
        raise Skip(f"{nif.name(i)}: segment 2 is not the right arm")

    used = np.unique(right)
    mirrored = verts[used].copy()
    for offset in (1, 7):
        mirrored[:, offset] ^= 0x80
    for offset in (normal, tangent):
        mirrored[:, offset] = 255 - mirrored[:, offset]
    weights = verts[used][:, skinat:skinat + 8].copy().view("<f2").astype(float)
    indices = slice(skinat + 8, skinat + 12)
    swap = {}
    for index in np.unique(verts[used][:, indices][weights > 0]):
        name = bones[index]
        other = name.replace("RArm_", "LArm_").replace("RArm", "LArm").replace("RBreast", "LBreast").replace("R_", "L_")
        if other not in bones and other in donor:
            add_bone(nif, i, other, donor)
            bone_data, bones = skin_of(nif, i)
        if other not in bones and "Finger" in other and "LArm_Hand" in bones:
            other = "LArm_Hand"
        if other not in bones or (other == name and re.search(r"RArm|RBreast|R_", name)):
            raise Skip(f"{nif.name(i)}: no left bone for {name}")
        swap[int(index)] = bones.index(other)
    for row in mirrored:
        for k in range(indices.start, indices.stop):
            row[k] = swap.get(int(row[k]), int(row[k]) if int(row[k]) < len(bones) else 0)

    # The shoulder seam: where the mirrored arm meets the torso, take the left vertex exactly (all but its UV)
    at_torso = {tuple(np.round(pos[k], 1)) for k in np.unique(torso)} if len(torso) else set()
    seam_left = [k for k in np.unique(old_left) if tuple(np.round(pos[k], 1)) in at_torso]
    for n, k in enumerate(used):
        if seam_left and tuple(np.round(pos[k], 1)) in at_torso:
            dist = [np.linalg.norm(pos[s] - pos[k] * (-1, 1, 1)) for s in seam_left]
            if min(dist) < 1.0:
                uv = mirrored[n, 8:12].copy()
                mirrored[n] = verts[seam_left[int(np.argmin(dist))]]
                mirrored[n, 8:12] = uv

    remap = np.full(len(verts), -1)
    remap[used] = np.arange(len(used))
    new_left = remap[right][:, ::-1] + len(verts)
    all_tris = np.concatenate([new_left if k == LEFT else piece(k) for k in range(len(segs))])
    all_verts = np.concatenate([verts, mirrored])
    keep = np.unique(all_tris)
    index = np.full(len(all_verts), -1)
    index[keep] = np.arange(len(keep))
    all_verts, all_tris = all_verts[keep], index[all_tris].astype("<u2")
    if len(all_verts) > 65535:
        raise Skip("too many vertices")

    # Segments: the left arm's pieces keep their entries and take the right arm's triangle ranges, the rest joins the last
    first = 1 + sum(1 + len(s["subs"]) for s in segs[:LEFT])
    nsub = len(segs[LEFT]["subs"])
    for k in range(first, first + nsub):
        user, bone, cuts = data[k]
        if user in PIPBOY_PIECES:
            data[k] = (4, bone, cuts)
    base = segs[LEFT]["start"]
    sizes = [s[1] for s in segs[RIGHT]["subs"]]
    if nsub:
        counts = [sizes[k] if k < len(sizes) else 0 for k in range(nsub)]
        counts[-1] += len(right) - sum(counts)
        offset = base
        for sub, count in zip(segs[LEFT]["subs"], counts):
            sub[0], sub[1] = offset, count
            offset += 3 * count
    shift = 3 * (len(new_left) - len(old_left))
    segs[LEFT]["count"] = len(new_left)
    for s in segs[LEFT + 1:]:
        s["start"] += shift
        for sub in s["subs"]:
            sub[0] += shift

    points = all_verts[:, :8].copy().view("<f2")[:, :3].astype(float)
    center = (points.min(0) + points.max(0)) / 2
    struct.pack_into("<4f", b, sphere, *center, np.linalg.norm(points - center, axis=1).max())
    body = all_verts.tobytes() + all_tris.tobytes()
    total = len(all_tris)
    struct.pack_into("<IHI", b, head + 8, total, len(all_verts), len(body))
    nif.blk[i][1] = b[:at] + body + build(total, segs, data, rest)
    spheres = nif.blk[bone_data][1]
    for r, l in swap.items():
        if r != l:
            radius = [struct.unpack_from("<f", spheres, 4 + 68 * k + 12)[0] for k in (r, l)]
            struct.pack_into("<f", spheres, 4 + 68 * l + 12, max(radius))


def third_person(original, donor):
    nif = Nif(original)
    if nif.out() != original:
        raise Skip("the file does not round trip")
    done, mirrored = [], 0
    for i, (kind, _) in enumerate(list(nif.blk)):
        if kind not in ("BSSubIndexTriShape", "BSTriShape"):
            continue
        name = nif.name(i)
        if "pipboy" in name.lower():
            nif.hide(lambda n, name=name: n == name)
            done.append(f"hid {name}")
            continue
        if ACCESSORY.search(name) or kind != "BSSubIndexTriShape":
            done.append(f"kept {name}")
            continue
        *_, verts, tris, tail = shape(nif, i)
        x = verts[:, :8].copy().view("<f2")[:, 0].astype(float)
        nprim, nseg, total = struct.unpack_from("<III", tail)
        if nseg < 5:                                    # a belt, a gun on the back: no arm in it
            done.append(f"kept {name}")
            continue
        segs = [{"start": start * 3, "count": count} for start, count, _ in segments(tail)[0]]
        right, left = segs[RIGHT]["count"], segs[LEFT]["count"]
        if right == 0 and left == 0:
            done.append(f"kept {name}")
        elif right == 0:
            arm_tris = tris[segs[LEFT]["start"] // 3:segs[LEFT]["start"] // 3 + left]
            if left == len(tris) and (SKIN.search(name) or np.abs(x[arm_tris]).max() < 36):
                nif.hide(lambda n, name=name: n == name)
                done.append(f"hid {name}")
            else:
                raise Skip(f"asymmetric: {name} is on the left arm only")
        elif SKIN.search(name) and left == right:
            done.append(f"kept {name}")
        else:
            if SKIN.search(name) and nseg != 7:         # a body part under the clothes, in its own layout
                done.append(f"kept {name}")
                continue
            if nseg != 7 or total <= nseg:
                raise Skip(f"{name}: an arm in {nseg} segments without the body's layout")
            arm(nif, i, donor, parse(tail))
            mirrored += 1
            done.append(f"mirrored {name}")
    if not mirrored:
        raise Skip("no shape with a right arm")
    return nif.out(), done
