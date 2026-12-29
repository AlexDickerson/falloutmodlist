"""Every left arm bone, as most vanilla first person meshes bind it."""
import struct
from lib import *
from lib import _index


def donors():
    """Every left arm bone, as most vanilla first person meshes bind it."""
    import collections
    mesh(r"armor\armyfatigues\fatiguesm1stperson.nif")
    seen = collections.defaultdict(collections.Counter)
    for path in sorted(_index):
        if "1stperson" not in path or not path.startswith("meshes\\"):
            continue
        try:
            m = Nif(mesh(path[7:]))
            for i, (kind, b) in enumerate(m.blk):
                if kind != "BSSkin::Instance":
                    continue
                _, bd, count = struct.unpack_from("<iiI", b)
                for k, ref in enumerate(struct.unpack_from(f"<{count}i", b, 12)):
                    name = m.name(ref)
                    if name.startswith(("LArm", "LBreast", "L_", "RArm", "RBreast", "R_")):
                        o = m.av(ref)
                        flags, = struct.unpack_from("<I", m.blk[ref][1], o)
                        rot = m.blk[bd][1][4 + 68 * k + 16:4 + 68 * k + 68]
                        seen[name][(bytes(rot), bytes(m.blk[bd][1][4 + 68 * k:4 + 68 * k + 16]), flags, bytes(m.blk[ref][1][o + 4:o + 56]))] += 1
        except Exception:
            pass
    found = {}
    for name, counter in seen.items():
        by_bind = collections.Counter()
        for (rot, sphere, flags, transform), n in counter.items():
            by_bind[rot] += n
        bind = by_bind.most_common(1)[0][0]
        rot, sphere, flags, transform = next(k for k, n in counter.most_common() if k[0] == bind)
        found[name] = (sphere + rot, flags, transform)
    return found
