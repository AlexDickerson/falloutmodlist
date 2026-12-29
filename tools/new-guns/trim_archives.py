"""Writes copies of two mods' general archives without the files that would replace other mods' files.

    python -I trim_archives.py --mods <folder with the unpacked gun mods> --out <folder>

L118A2 (the L115A3 and C14) carries six changed copies of the game's behaviour graphs. They would win over the ones of
Tactical Reload, See-Through Scopes and the like. M2Agency carries a loot script of the same name as other mods',
with other content, and has no quest that runs it. The archives are only rearranged; no file in them is changed.
"""
import argparse
import os
import struct

DROP = {
    "l118a2 - main.ba2": {
        "meshes\\actors\\character\\behaviors\\raiderrootbehavior.hkx",
        "meshes\\actors\\character\\behaviors\\weaponbehavior.hkx",
        "meshes\\actors\\character\\_1stperson\\behaviors\\gunbehavior.hkx",
        "meshes\\actors\\character\\_1stperson\\behaviors\\rootbehavior.hkx",
        "meshes\\actors\\powerarmor\\behaviors\\powerarmorbehavior.hkx",
        "meshes\\actors\\powerarmor\\_1stperson\\behaviors\\powerarmorfirstroot.hkx",
    },
    "m2agency - main.ba2": {"scripts\\dank_gunllinject.pex"},
}


def trim(source, target, drop):
    with open(source, "rb") as f:
        magic, version, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
        assert (magic, version, kind) == (b"BTDX", 1, b"GNRL"), source
        entries = [list(struct.unpack("<I4sIIQIII", f.read(36))[0:8]) for _ in range(count)]
        f.seek(names_at)
        names = [f.read(struct.unpack("<H", f.read(2))[0]) for _ in range(count)]
        low = [n.decode("cp1252").lower().replace("/", "\\") for n in names]
        assert drop <= set(low), f"{source}: not there: {drop - set(low)}"
        keep = [i for i in range(count) if low[i] not in drop]
        at = 24 + 36 * len(keep)
        head, data = [], []
        for i in keep:
            hashed, ext, folder, flags, offset, packed, size, end = entries[i]
            f.seek(offset)
            block = f.read(packed or size)
            head.append(struct.pack("<I4sIIQIII", hashed, ext, folder, flags, at, packed, size, end))
            data.append(block)
            at += len(block)
    with open(target, "wb") as f:
        f.write(struct.pack("<4sI4sIQ", b"BTDX", 1, b"GNRL", len(keep), at))
        f.write(b"".join(head) + b"".join(data))
        f.write(b"".join(struct.pack("<H", len(names[i])) + names[i] for i in keep))
    return count, len(keep)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mods", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    found = {n.lower(): os.path.join(folder, n) for folder, _, files in os.walk(args.mods) for n in files
             if n.lower() in DROP}
    for name, drop in DROP.items():
        before, after = trim(found[name], os.path.join(args.out, os.path.basename(found[name])), drop)
        print(f"{os.path.basename(found[name])}: {before} -> {after} files")
