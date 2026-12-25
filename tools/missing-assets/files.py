"""Virtual Data folder: which file the game would load for each path. Read-only."""
import os
import re
import struct
import zlib
from collections import defaultdict

import esp

BASE_STEMS = re.compile(r"^(fallout4|dlc[a-z]+(0\d)?|dlcultrahighresolution|cc[a-z]{3}fo4\d+.*) - ", re.I)


class Archive:
    def __init__(self, path):
        self.path, self.names, self.error = path, [], None
        with open(path, "rb") as f:
            head = f.read(24)
            if len(head) < 24 or head[:4] != b"BTDX":
                self.error = "not a BA2"
                return
            _, self.version, kind, count, at = struct.unpack("<4sI4sIQ", head)
            self.kind = kind.decode("latin1")
            f.seek(at)
            raw = f.read()
        pos = 0
        for _ in range(count):
            size = struct.unpack_from("<H", raw, pos)[0]
            self.names.append(raw[pos + 2:pos + 2 + size].decode("latin1").replace("\\", "/").lower())
            pos += 2 + size

    def read(self, index):
        if self.kind == "DX10":
            return self.read_texture(index)
        with open(self.path, "rb") as f:
            f.seek(24 + 36 * index)
            offset, packed, size = struct.unpack_from("<QII", f.read(36), 16)
            f.seek(offset)
            raw = f.read(packed or size)
        return zlib.decompress(raw) if packed else raw

    def read_texture(self, index):
        """Texture archives drop the DDS header, so rebuild it."""
        with open(self.path, "rb") as f:
            f.seek(24)
            for i in range(index + 1):
                head = f.read(24)
                chunks = f.read(24 * head[13])
            height, width, mips, fmt, cube = struct.unpack_from("<HHBBB", head, 16)
            data = b""
            for i in range(head[13]):
                offset, packed, size = struct.unpack_from("<QII", chunks, 24 * i)
                f.seek(offset)
                raw = f.read(packed or size)
                data += zlib.decompress(raw) if packed else raw
        cube &= 1
        old = {71: b"DXT1", 74: b"DXT3", 77: b"DXT5"}.get(fmt)
        out = struct.pack("<4s7I44x", b"DDS ", 124, 0x21007, height, width, 0, 0, mips)
        out += struct.pack("<2I4s5I", 32, 4, old or b"DX10", 0, 0, 0, 0, 0)
        out += struct.pack("<5I", 0x401008 if mips > 1 or cube else 0x1000, 0xFE00 if cube else 0, 0, 0, 0)
        if not old:
            out += struct.pack("<5I", fmt, 3, 4 if cube else 0, 1, 0)
        return out + data


class Files:
    """index: path -> (source label, is base game, reader info)."""

    def __init__(self, mo2, data, profile, plugin_names):
        self.index, self.unloaded, self.problems = {}, {}, []
        self.folders = defaultdict(int)
        hidden = []
        prof = os.path.join(mo2, "profiles", profile)
        roots = [("overwrite", os.path.join(mo2, "overwrite"))]
        roots += [(l[1:], os.path.join(mo2, "mods", l[1:]))
                  for l in esp.lines(os.path.join(prof, "modlist.txt"))
                  if l[0] == "+" and not l.endswith("_separator")]
        roots.append(("(game)", data))
        ba2s = {}
        for label, root in roots:
            for folder, dirs, names in os.walk(root):
                rel = os.path.relpath(folder, root).replace("\\", "/").lower()
                rel = "" if rel == "." else rel + "/"
                for n in names:
                    low = n.lower()
                    if ".mohidden" in rel or low.endswith(".mohidden"):
                        hidden.append((label, os.path.join(folder, n), (rel + low).replace(".mohidden", "")))
                        continue
                    if low.endswith(".ba2") and not rel:
                        ba2s.setdefault(low, (label, os.path.join(folder, n)))
                    elif (rel or label != "(game)"):
                        self.index.setdefault(rel + low, (label, label == "(game)", os.path.join(folder, n), None))
        listed = set()
        for ini in ("fallout4.ini", "fallout4custom.ini"):
            p = os.path.join(prof, ini)
            if os.path.exists(p):
                for l in open(p, encoding="utf-8-sig", errors="replace"):
                    if l.strip().lower().startswith("sresource") and "=" in l:
                        listed |= {x.strip().lower() for x in l.split("=", 1)[1].split(",")}
        order = {n.lower().rsplit(".", 1)[0]: i for i, n in enumerate(plugin_names)}
        loaded = []
        for low, (label, path) in ba2s.items():
            stem, _, part = low[:-4].rpartition(" - ")
            base = label == "(game)" and bool(BASE_STEMS.match(low))
            ok = base or low in listed or (stem in order and re.match(r"(main|textures|voices_en)$", part))
            arc = Archive(path)
            if arc.error:
                self.problems.append((label, os.path.basename(path), arc.error))
                continue
            if arc.version != 1:
                self.problems.append((label, os.path.basename(path), f"archive version {arc.version}; 1.10.163 needs 1"))
                ok = False
            if not ok:
                self.problems.append((label, os.path.basename(path), "not loaded: no matching active plugin or suffix"))
                for n in arc.names:
                    self.unloaded.setdefault(n, label)
                continue
            loaded.append((-order.get(stem, -1), label, base, arc))
        loaded.sort(key=lambda x: x[0])     # last plugin wins, so index it first
        for _, label, base, arc in loaded:
            for i, n in enumerate(arc.names):
                self.index.setdefault(n, (label, base, arc, i))
        # Files hidden in MO2 (merged into another archive, supposedly) that the game can't find anywhere.
        self.hidden = {}
        for label, path, rel in hidden:
            inside = [rel]
            if rel.endswith(".ba2"):
                inside = Archive(path).names
            for n in inside:
                if "/" in n and n not in self.index:
                    self.hidden.setdefault(n, (label, os.path.basename(path) if rel.endswith(".ba2") else "loose"))
        for p in self.index:
            cut = p.rfind("/")
            while cut > 0:
                self.folders[p[:cut]] += 1
                cut = p.rfind("/", 0, cut)

    def read(self, path):
        _, _, where, i = self.index[path]
        if i is not None:
            return where.read(i)
        with open(where, "rb") as f:
            return f.read()


def norm(raw, root):
    """Path as stored in a record or model -> path under Data."""
    p = raw.strip().replace("\\", "/").lower()
    while "//" in p:
        p = p.replace("//", "/")
    p = p.lstrip("/")
    at = p.rfind("/" + root + "/")
    if at >= 0:
        return p[at + 1:]
    if p.startswith("data/"):
        p = p[5:]
    return p if p.startswith(root + "/") else root + "/" + p


def nif_types(b):
    """(block types, type index per block, offset of the table of block sizes)."""
    end = b.index(b"\n", 0, 128) + 1
    pos = end + 4 + 1 + 4
    blocks, bsver = struct.unpack_from("<II", b, pos)
    pos += 8
    if struct.unpack_from("<I", b, end)[0] != 0x14020007 or bsver < 130:
        raise ValueError(f"not a Fallout 4 model (stream {bsver})")
    # author, process script, export script, and max file path in stream 130
    for _ in range(4 if bsver == 130 else 3):
        pos += 1 + b[pos]
    types = []
    kinds = struct.unpack_from("<H", b, pos)[0]
    pos += 2
    for _ in range(kinds):
        n = struct.unpack_from("<I", b, pos)[0]
        types.append(b[pos + 4:pos + 4 + n].decode("latin1"))
        pos += 4 + n
    idx = struct.unpack_from(f"<{blocks}H", b, pos)
    return types, idx, pos + 2 * blocks


def nif_blocks(b):
    """(block types, type index per block, block offsets, strings)."""
    types, idx, pos = nif_types(b)
    blocks = len(idx)
    sizes = struct.unpack_from(f"<{blocks}I", b, pos)
    pos += 4 * blocks
    count = struct.unpack_from("<I", b, pos)[0]
    pos += 8
    strings = []
    for _ in range(count):
        n = struct.unpack_from("<I", b, pos)[0]
        strings.append(b[pos + 4:pos + 4 + n].decode("latin1"))
        pos += 4 + n
    pos += 4 + 4 * struct.unpack_from("<I", b, pos)[0]
    starts = []
    for s in sizes:
        starts.append(pos)
        pos += s
    return types, idx, starts, strings


def connect_points(b):
    """Names a model offers (P-...) and names it plugs into (C-...)."""
    types, idx, starts, _ = nif_blocks(b)
    offers, needs = [], []

    def text(at):
        n = struct.unpack_from("<I", b, at)[0]
        return b[at + 4:at + 4 + n].decode("latin1").rstrip("\0"), at + 4 + n

    for i, at in enumerate(starts):
        t = types[idx[i] & 0x7FFF]
        if t == "BSConnectPoint::Parents":
            n, at = struct.unpack_from("<I", b, at + 4)[0], at + 8
            for _ in range(n):
                _, at = text(at)
                name, at = text(at)
                at += 32
                offers.append(name)
        elif t == "BSConnectPoint::Children":
            n, at = struct.unpack_from("<I", b, at + 5)[0], at + 9
            for _ in range(n):
                name, at = text(at)
                needs.append(name)
    return offers, needs


def nif_refs(b):
    """(materials, [(slot, texture)] used without a material, behaviour files)."""
    types, idx, starts, strings = nif_blocks(b)
    blocks, count = len(starts), len(strings)
    mats, texs, hkx = set(), set(), set()
    for i, at in enumerate(starts):
        t = types[idx[i] & 0x7FFF]
        if t == "BSBehaviorGraphExtraData":
            s = struct.unpack_from("<I", b, at + 4)[0]
            if s < count and strings[s]:
                hkx.add(strings[s])
        if t not in ("BSLightingShaderProperty", "BSEffectShaderProperty"):
            continue
        light = t[2] == "L"
        q = at + (4 if light else 0)
        name, extra = struct.unpack_from("<iI", b, q)
        q += 8 + 4 * extra + 4 + 8 + 16
        name = strings[name] if 0 <= name < count else ""
        if name.lower().endswith((".bgsm", ".bgem")):
            mats.add(name)
        elif light:
            s = struct.unpack_from("<i", b, q)[0]
            if 0 <= s < blocks and types[idx[s] & 0x7FFF] == "BSShaderTextureSet":
                p = starts[s] + 4
                for k in range(struct.unpack_from("<I", b, starts[s])[0]):
                    n = struct.unpack_from("<I", b, p)[0]
                    v = b[p + 4:p + 4 + n].decode("latin1").rstrip("\0")
                    if v:
                        texs.add((("diffuse", "normal", "glow", "greyscale", "envmap", "envmask", "wrinkle", "specular")[k] if k < 8 else str(k), v))
                    p += 4 + n
        else:
            n = struct.unpack_from("<I", b, q)[0]
            v = b[q + 4:q + 4 + n].decode("latin1").rstrip("\0")
            if v:
                texs.add(("diffuse", v))
    return mats, texs, hkx


SM = ("diffuse", "normal", "specular", "greyscale", "envmap", "glow", "innerlayer", "wrinkle", "displacement")
SM3 = ("diffuse", "normal", "specular", "greyscale", "glow", "wrinkle", "specular2", "lighting", "flow", "distance")
EM = ("diffuse", "greyscale", "envmap", "normal", "envmask")


def material_refs(b):
    kind, ver = struct.unpack_from("<4sI", b)
    if kind not in (b"BGSM", b"BGEM"):
        if b.lstrip()[:1] == b"{":
            import json
            j = json.loads(b.decode("utf-8-sig"))
            keys = (("sDiffuseTexture", "diffuse"), ("sBaseTexture", "diffuse"), ("sNormalTexture", "normal"),
                    ("sSmoothSpecTexture", "specular"), ("sGreyscaleTexture", "greyscale"),
                    ("sEnvmapTexture", "envmap"), ("sGlowTexture", "glow"))
            return [(s, j[k]) for k, s in keys if j.get(k)]
        raise ValueError("not a material file")
    pos = 57 + (5 if ver < 10 else 1) + 1 + (1 if ver >= 6 else 0)
    slots = EM if kind == b"BGEM" else SM3 if ver > 2 else SM
    out = []
    for s in slots:
        n = struct.unpack_from("<I", b, pos)[0]
        if n > 1024:
            raise ValueError("unreadable material")
        v = b[pos + 4:pos + 4 + n].decode("latin1").rstrip("\0")
        if v:
            out.append((s, v))
        pos += 4 + n
    return out
