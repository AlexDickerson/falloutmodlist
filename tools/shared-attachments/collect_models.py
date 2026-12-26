"""Copies the shape of every gun and sight model, and every pose, on a list into one small zip. Read-only on the modlist and game folders.

Keeps node positions, connect points, vertex positions and triangles; leaves out textures, normals and collision.

    python -B collect_models.py --tools <missing-assets v4 folder> --mo2 <MO2 folder> --data <game Data>
                                --list <models.txt> --out <results folder>
"""
import argparse
import os
import pickle
import struct
import sys
import zipfile


def blocks(b):
    """[(block type, bytes)] and the string list of a Fallout 4 nif."""
    p = b.index(b"\n") + 1
    p += 5                                                  # version, byte order
    _, n, bs = struct.unpack_from("<III", b, p); p += 12
    for _ in range(4 if bs >= 130 else 3):
        p += 1 + b[p]
    kinds = []
    count = struct.unpack_from("<H", b, p)[0]; p += 2
    for _ in range(count):
        size = struct.unpack_from("<I", b, p)[0]
        kinds.append(b[p + 4:p + 4 + size].decode("latin1")); p += 4 + size
    index = struct.unpack_from("<%dH" % n, b, p); p += 2 * n
    sizes = struct.unpack_from("<%dI" % n, b, p); p += 4 * n
    count = struct.unpack_from("<I", b, p)[0]; p += 8
    words = []
    for _ in range(count):
        size = struct.unpack_from("<I", b, p)[0]
        words.append(b[p + 4:p + 4 + size].decode("latin1")); p += 4 + size
    p += 4 + 4 * struct.unpack_from("<I", b, p)[0]
    out = []
    for i, size in zip(index, sizes):
        out.append((kinds[i & 0x7FFF], b[p:p + size])); p += size
    return out, words


def shrink(b):
    """The parts of a model that say where things are."""
    out = []
    blks, words = blocks(b)
    for kind, d in blks:
        if "TriShape" in kind:
            p = 4 + 4 + 4 * struct.unpack_from("<I", d, 4)[0] + 8 + 52 + 4      # name, extra data, controller, flags, place, collision
            p += 16                                                             # bounding sphere
            if kind == "BSDynamicTriShape":
                pass                                                            # same layout up to the vertex data
            links = struct.unpack_from("<3i", d, p); p += 12                    # skin, shader, alpha
            desc, tris, verts, size = struct.unpack_from("<QIHI", d, p); at = p; p += 18
            step, full = (desc & 0xF) * 4, (desc >> 54) & 1
            wide, skin = 12 if full else 6, ((desc >> 28) & 0xF) * 4
            has_skin = links[0] >= 0 and (desc >> 50) & 1
            points = bones = faces = b""
            if size:
                points = b"".join(d[o:o + wide] for o in range(p, p + verts * step, step))
                if has_skin:
                    bones = b"".join(d[o + skin:o + skin + 12] for o in range(p, p + verts * step, step))
                faces = d[p + verts * step:p + verts * step + 6 * tris]
            out.append((kind, d[:at], links, full, verts, points, bones, faces))
        elif kind.startswith(("bhk", "NiTextureEffect")) or len(d) > 200000:
            out.append((kind, b""))
        else:
            out.append((kind, d))
    return out, words


def main():
    ap = argparse.ArgumentParser()
    for name in ("tools", "mo2", "data", "list", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--profile", default="Simple Ammo Switch")
    a = ap.parse_args()
    sys.path.insert(0, a.tools)
    import esp
    import files as vf
    plugins, _ = esp.load_order(a.mo2, a.data, a.profile)
    v = vf.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
    os.makedirs(a.out, exist_ok=True)
    good = bad = 0
    with zipfile.ZipFile(os.path.join(a.out, "models.zip"), "w", zipfile.ZIP_DEFLATED) as pack, \
            open(os.path.join(a.out, "models.tsv"), "w", encoding="utf-8") as log:
        for path in open(a.list, encoding="utf-8").read().split("\n"):
            if not path:
                continue
            if path not in v.index:
                log.write(path + "\tMISSING\n"); bad += 1
                continue
            try:
                if path.endswith(".hkx"):
                    pack.writestr(path, v.read(path))       # a pose, copied as it is
                else:
                    pack.writestr(path + ".pickle", pickle.dumps(shrink(v.read(path)), 4))
                log.write(f"{path}\t{v.index[path][0]}\n"); good += 1
            except Exception as error:
                log.write(f"{path}\tUNREADABLE {error!r}\n"); bad += 1
    print(good, "models copied,", bad, "missing or unreadable")


if __name__ == "__main__":
    main()
