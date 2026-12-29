"""Do the meshes' own left bones bind as the donor's do? A large difference would put added bones in the wrong place."""
import json, struct, collections
from lib import *
B = json.load(open(WORK / "built.json"))
worst = collections.defaultdict(float)
ref = {}
for p in B:
    if "md5" not in B[p]:
        continue
    m = Nif((OUT / "Meshes" / relative(p)).read_bytes())
    for i, (kind, b) in enumerate(m.blk):
        if kind == "BSSkin::Instance":
            _, bd, count = struct.unpack_from("<iiI", b)
            for k, r in enumerate(struct.unpack_from(f"<{count}i", b, 12)):
                name = m.name(r)
                if name.startswith("LArm"):
                    v = np.array(struct.unpack_from("<13f", m.blk[bd][1], 4 + 68 * k + 16))
                    ref.setdefault(name, v)
                    worst[p] = max(worst[p], np.abs(v - ref[name]).max())
bad = {p: round(float(v), 3) for p, v in worst.items() if v > 0.05}
print("meshes with a left bone bound differently:", len(bad), list(bad.items())[:8])
