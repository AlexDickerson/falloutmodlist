"""python3 nifcheck.py FOLDER...: lists shaders and shapes that point at a wrong block or a text that doesn't exist. The game crashes on such a model.
Run it on every finished build; it must print 0 for each folder."""
import os
import struct
import sys

from nifio import Nif

SHADERS = ("BSLightingShaderProperty", "BSEffectShaderProperty", "BSWaterShaderProperty", "BSSkyShaderProperty")


def faults(path):
    with open(path, "rb") as f:
        n = Nif(f.read())
    types = [b[0] for b in n.blk]
    ok = lambda j, kinds: j == -1 or 0 <= j < len(types) and types[j] in kinds
    text = lambda x: -1 <= x < len(n.str)
    out = []
    for i, (t, b) in enumerate(n.blk):
        if t == "BSLightingShaderProperty":
            name, extra = struct.unpack_from("<iI", b, 4)
            p = 12 + 4 * extra + 28
            textures, material = struct.unpack_from("<i", b, p)[0], struct.unpack_from("<i", b, p + 20)[0]
            if not (text(name) and text(material)):
                out.append((i, "text"))
            if not ok(textures, ("BSShaderTextureSet",)):
                out.append((i, "textures"))
        elif t in ("BSTriShape", "BSSubIndexTriShape", "NiNode", "BSFadeNode"):
            if not text(struct.unpack_from("<i", b)[0]):
                out.append((i, "text"))
            if "TriShape" in t:
                skin, shader, alpha = struct.unpack_from("<3i", b, n.av(i) + 76)
                if not (ok(skin, ("BSSkin::Instance", "NiSkinInstance")) and ok(shader, SHADERS) and ok(alpha, ("NiAlphaProperty",))):
                    out.append((i, "shape"))
            elif any(not -1 <= j < len(types) for j in n.kids(i)):
                out.append((i, "child"))
    return out


if __name__ == "__main__":
    total = 0
    for folder in sys.argv[1:]:
        bad = {}
        for a, _, files in os.walk(folder):
            for f in files:
                if f.endswith(".nif") and (x := faults(os.path.join(a, f))):
                    bad[f] = x
        print(folder, len(bad), bad)
        total += len(bad)
    sys.exit(bool(total))
