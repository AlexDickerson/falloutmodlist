"""Makes the white paint for leather armor from the game's own files: textures and materials, into an MO2-style folder.

python white_leather.py <folder with torso_d.dds, torsostuds_d.dds and the three materials> <out>

The results are edits of Bethesda's files, so they stay out of this repo."""
import io
import os
import struct
import sys

from PIL import Image

NAMES = {"torso": ("torso.bgsm", "torso_d.dds"), "metal": ("torsometalpieces.bgsm", "torso_d.dds"), "studs": ("torsostuds.bgsm", "torsostuds_d.dds")}


def white(image):
    """Worn off-white: the light and dark of the leather stay, most of the color goes."""
    r, g, b, a = image.convert("RGBA").split()
    grey = Image.merge("RGB", (r, g, b)).convert("L")
    level = lambda top: grey.point([min(255, int(top * min(1, (v / 255) ** 0.28 * 1.22))) for v in range(256)])
    return Image.merge("RGBA", (level(236), level(230), level(216), a))


def save(image, path):
    data, size, levels = b"", image.size, 0
    while True:
        out = io.BytesIO()
        image.resize(size, Image.Resampling.BOX).save(out, "DDS", pixel_format="DXT5")
        data += out.getvalue()[128:]
        levels += 1
        if size == (1, 1):
            break
        size = max(1, size[0] // 2), max(1, size[1] // 2)
    wide, high = image.size
    head = struct.pack("<4s7I44x", b"DDS ", 124, 0xA1007, high, wide, wide * high, 0, levels)
    head += struct.pack("<II4s5I", 32, 4, b"DXT5", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x401008, 0, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(head + data)


def main(source, out):
    textures, materials = (os.path.join(out, kind, "IronManSuits") for kind in ("Textures", "Materials"))
    os.makedirs(textures, exist_ok=True)
    os.makedirs(materials, exist_ok=True)
    done = {}
    for name, (material, texture) in NAMES.items():
        if texture not in done:
            done[texture] = "Leather" + ("Studs" if "studs" in texture else "") + "White_d.dds"
            save(white(Image.open(os.path.join(source, texture))), os.path.join(textures, done[texture]))
        raw = open(os.path.join(source, material), "rb").read()
        at = raw.lower().index(texture.encode())
        at = raw.lower().rindex(b"armor/leather/", 0, at)
        size = struct.unpack_from("<I", raw, at - 4)[0]
        assert raw[at + size - 1] == 0 and 10 < size < 100
        path = ("IronManSuits/" + done[texture]).encode() + b"\0"
        with open(os.path.join(materials, f"Leather{name.title()}White.bgsm"), "wb") as f:
            f.write(raw[:at - 4] + struct.pack("<I", len(path)) + path + raw[at + size:])


if __name__ == "__main__":
    main(*sys.argv[1:])
