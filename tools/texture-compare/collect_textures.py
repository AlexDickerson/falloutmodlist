"""Collects what is needed to compare gun and part textures. Read-only on the modlist and game folders; writes only into --out.

For every model on the list: its shapes, the material of each, how big its surface is next to its texture, and 300 random
points of that surface. For every material they use: the file. For every texture: size, format, source and a small mip.

    python -B collect_textures.py --mo2 <MO2 folder> --data <game Data> --list <models.txt> --out <results folder>
"""
import argparse, array, json, math, os, pickle, random, struct, sys, time, zipfile, zlib
import esp
import files as vf

FMT = {71: (8, 4), 72: (8, 4), 74: (16, 4), 75: (16, 4), 77: (16, 4), 78: (16, 4), 80: (8, 4), 81: (8, 4), 83: (16, 4), 84: (16, 4),
       95: (16, 4), 96: (16, 4), 98: (16, 4), 99: (16, 4), 28: (4, 1), 29: (4, 1), 87: (4, 1), 91: (4, 1), 88: (4, 1), 61: (1, 1), 85: (2, 1), 86: (2, 1)}
CC = {b"DXT1": 71, b"DXT3": 74, b"DXT5": 77, b"ATI1": 80, b"BC4U": 80, b"ATI2": 83, b"BC5U": 83, b"BC5S": 84}


def mip_size(fmt, w, h):
    size, cell = FMT[fmt]
    return max(1, (w + cell - 1) // cell) * max(1, (h + cell - 1) // cell) * size


def pick(w, h, mips, want):
    """Which mip is at most `want` on its long side."""
    m = 0
    while max(w >> m, h >> m) > want and m + 1 < mips:
        m += 1
    return m


def dds(fmt, w, h, data):
    return struct.pack("<4s7I44x", b"DDS ", 124, 0x1007, h, w, 0, 0, 1) + struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0) \
        + struct.pack("<5I", 0x1000, 0, 0, 0, 0) + struct.pack("<5I", fmt, 3, 0, 1, 0) + data


class Textures:
    def __init__(self, v):
        self.v, self.tables = v, {}

    def table(self, arc):
        if arc.path not in self.tables:
            with open(arc.path, "rb") as f:
                f.seek(16)
                raw = open(arc.path, "rb")
                names_at = struct.unpack("<Q", f.read(8))[0]
                raw.seek(24)
                # headers sit at the front; read enough for all of them
                need, rows, p = b"", [], 0
                buf = raw.read(24 * len(arc.names) * 6 + 4096)
                for _ in arc.names:
                    while p + 24 > len(buf) or p + 24 + 24 * buf[p + 13] > len(buf):
                        more = raw.read(1 << 20)
                        if not more:
                            raise ValueError("short archive")
                        buf += more
                    n = buf[p + 13]
                    rows.append((buf[p:p + 24], buf[p + 24:p + 24 + 24 * n]))
                    p += 24 + 24 * n
                raw.close()
            self.tables[arc.path] = rows
        return self.tables[arc.path]

    def get(self, path, want):
        """(width, height, mips, format, bytes stored, small dds or None)"""
        label, base, where, i = self.v.index[path]
        if i is not None and where.kind == "DX10":
            head, chunks = self.table(where)[i]
            h, w, mips, fmt, cube = struct.unpack_from("<HHBBB", head, 16)
            total, out = 0, None
            m = pick(w, h, mips, want)
            for c in range(head[13]):
                offset, packed, size, a, b = struct.unpack_from("<QIIHH", chunks, 24 * c)
                total += packed or size
                if a <= m <= b and fmt in FMT and not cube & 1:
                    with open(where.path, "rb") as f:
                        f.seek(offset)
                        raw = f.read(packed or size)
                    raw = zlib.decompress(raw) if packed else raw
                    at = sum(mip_size(fmt, max(1, w >> k), max(1, h >> k)) for k in range(a, m))
                    ww, hh = max(1, w >> m), max(1, h >> m)
                    out = dds(fmt, ww, hh, raw[at:at + mip_size(fmt, ww, hh)])
            return w, h, mips, fmt, total, out
        raw = self.v.read(path)
        if raw[:4] != b"DDS ":
            raise ValueError("not a DDS")
        h, w = struct.unpack_from("<2I", raw, 12)
        mips = max(1, struct.unpack_from("<I", raw, 28)[0])
        flags, cc, bits = struct.unpack_from("<I4sI", raw, 80)
        at, fmt = 128, 0
        if flags & 4 and cc == b"DX10":
            fmt, at = struct.unpack_from("<I", raw, 128)[0], 148
        elif flags & 4:
            fmt = CC.get(cc, 0)
        elif bits == 32:
            fmt = 87 if struct.unpack_from("<I", raw, 92)[0] == 0xFF0000 else 28
        elif bits == 8:
            fmt = 61
        out = None
        if fmt in FMT:
            m = pick(w, h, mips, want)
            at += sum(mip_size(fmt, max(1, w >> k), max(1, h >> k)) for k in range(m))
            ww, hh = max(1, w >> m), max(1, h >> m)
            out = dds(fmt, ww, hh, raw[at:at + mip_size(fmt, ww, hh)])
        return w, h, mips, fmt, len(raw), out


def half(x):
    return struct.pack("<e", max(-60000, min(60000, x)))


def shapes(b, rng):
    """[(name, material, shader type, inline block, hidden, verts, tris, surface, texture repeats per unit, points)]"""
    types, idx, starts, strings = vf.nif_blocks(b)
    starts = starts + [len(b)]
    name_of = lambda n: strings[n] if 0 <= n < len(strings) else ""
    out, scale, seen = [], {}, set()

    def head(at):
        name, extra = struct.unpack_from("<iI", b, at)
        p = at + 8 + 4 * extra + 4
        return name_of(name), struct.unpack_from("<I", b, p)[0], struct.unpack_from("<f", b, p + 4 + 48)[0], p + 60

    def walk(i, big, hidden):
        if i in seen or not 0 <= i < len(idx):
            return
        seen.add(i)
        kind = types[idx[i] & 0x7FFF]
        at = starts[i]
        if "TriShape" in kind:
            name, flags, own, p = head(at)
            p += 16
            skin, shader, alpha = struct.unpack_from("<3i", b, p); p += 12
            desc, tris, verts, size = struct.unpack_from("<QIHI", b, p); p += 18
            step, full = (desc & 0xF) * 4, (desc >> 54) & 1
            uvo = ((desc >> 8) & 0xF) * 4
            mat, stype, inline = "", "", b""
            if 0 <= shader < len(idx):
                stype = types[idx[shader] & 0x7FFF]
                mat = name_of(struct.unpack_from("<i", b, starts[shader] + (4 if stype == "BSLightingShaderProperty" else 0))[0])
                inline = b[starts[shader]:starts[shader + 1]]
            alpha_b = b[starts[alpha]:starts[alpha + 1]] if 0 <= alpha < len(idx) else b""
            s = abs(big * own)
            area = dens = 0.0
            pts = b""
            if size and tris and (desc >> 45) & 1:
                fp = struct.Struct("<3f" if full else "<3e")
                fu = struct.Struct("<2e")
                faces = array.array("H")
                fa = p + verts * step
                faces.frombytes(b[fa:fa + 6 * tris])
                pickt = range(tris) if tris <= 2500 else sorted(rng.sample(range(tris), 2500))
                rows, w3 = [], []
                for t in pickt:
                    i0, i1, i2 = faces[3 * t], faces[3 * t + 1], faces[3 * t + 2]
                    if max(i0, i1, i2) >= verts:
                        continue
                    a, c, d = (fp.unpack_from(b, p + k * step) for k in (i0, i1, i2))
                    ua, uc, ud = (fu.unpack_from(b, p + k * step + uvo) for k in (i0, i1, i2))
                    e = [c[k] - a[k] for k in range(3)]; g = [d[k] - a[k] for k in range(3)]
                    x = math.sqrt((e[1] * g[2] - e[2] * g[1]) ** 2 + (e[2] * g[0] - e[0] * g[2]) ** 2 + (e[0] * g[1] - e[1] * g[0]) ** 2) / 2 * s * s
                    y = abs((uc[0] - ua[0]) * (ud[1] - ua[1]) - (uc[1] - ua[1]) * (ud[0] - ua[0])) / 2
                    if x > 1e-9 and x < 1e9 and y < 1e9:
                        rows.append((math.sqrt(y / x), x, ua, uc, ud)); w3.append(x)
                if rows:
                    whole = sum(w3)
                    area = whole * tris / len(pickt)
                    run = 0
                    for r in sorted(rows, key=lambda r: r[0]):
                        run += r[1]
                        if run >= whole / 2:
                            dens = r[0]
                            break
                    q = []
                    for r in rng.choices(rows, weights=w3, k=300):
                        u, v = rng.random(), rng.random()
                        if u + v > 1:
                            u, v = 1 - u, 1 - v
                        for k in (0, 1):
                            q.append(half(r[2][k] + u * (r[3][k] - r[2][k]) + v * (r[4][k] - r[2][k])))
                    pts = b"".join(q)
            out.append((name, mat, stype, inline, bool(hidden or flags & 1), verts, tris, area, dens, pts, alpha_b))
            return
        if kind.endswith("Node") or kind.startswith(("BSFade", "BSLeaf", "BSOrdered", "NiSwitch", "BSMultiBound", "BSValue")):
            try:
                name, flags, own, p = head(at)
                n = struct.unpack_from("<I", b, p)[0]
                for c in struct.unpack_from("<%di" % n, b, p + 4):
                    walk(c, big * own if i else big, hidden or bool(flags & 1))
            except struct.error:
                pass
    walk(0, 1.0, False)
    texts = {}
    for i in range(len(idx)):
        if types[idx[i] & 0x7FFF] == "BSShaderTextureSet":
            p = starts[i] + 4
            row = []
            for _ in range(struct.unpack_from("<I", b, starts[i])[0]):
                n = struct.unpack_from("<I", b, p)[0]
                row.append(b[p + 4:p + 4 + n].decode("latin1").rstrip("\0")); p += 4 + n
            texts[i] = row
    return out, texts


def main():
    ap = argparse.ArgumentParser()
    for name in ("mo2", "data", "list", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--keep", help="models to copy whole, with their textures at up to 1024 pixels, into assets.zip")
    ap.add_argument("--profile", default="Simple Ammo Switch")
    a = ap.parse_args()
    t0 = time.time()
    say = lambda *x: print(f"{time.time() - t0:6.1f}s", *x, flush=True)
    plugins, gone = esp.load_order(a.mo2, a.data, a.profile)
    v = vf.Files(a.mo2, a.data, a.profile, [p.name for p in plugins])
    say(len(plugins), "plugins", len(v.index), "files")
    swaps, uses = {}, {}
    for p in plugins:
        for sig, form, flags, off, n in p.records({"MSWP", "OMOD", "WEAP"}):
            k = p.key(form)
            row, props = [], []
            for s, raw in esp.subs(p.data(flags, off, n)):
                if sig == "MSWP" and s in ("BNAM", "SNAM", "CNAM"):
                    row.append((s, raw if s == "CNAM" else raw.rstrip(b"\0").decode("cp1252", "replace")))
                elif sig != "MSWP" and s in ("MODS", "MO4S", "MODC", "MODF", "MO4C"):
                    row.append((s, p.key(struct.unpack_from("<I", raw)[0]) if s in ("MODS", "MO4S") else raw))
                elif sig == "OMOD" and s == "DATA" and len(raw) >= 8:
                    inc, m = struct.unpack_from("<2I", raw)
                    q = len(raw) - 24 * m
                    if q > 0:
                        props = [(raw[q + 24 * i], struct.unpack_from("<H", raw, q + 24 * i + 8)[0], p.key(struct.unpack_from("<I", raw, q + 24 * i + 12)[0]))
                                 for i in range(m) if raw[q + 24 * i] in (4, 6)]
            if sig == "MSWP":
                swaps[k] = row
            else:
                uses[k] = (row, props)
    uses = {k: (r, [x for x in ps if x[2] in swaps]) for k, (r, ps) in uses.items()}
    uses = {k: x for k, x in uses.items() if x[0] or x[1]}
    say(len(swaps), "material swaps,", len(uses), "records with one")
    os.makedirs(a.out, exist_ok=True)
    rng, models, mats, bad, texs = random.Random(1), {}, set(), {}, {}
    for path in open(a.list, encoding="utf-8").read().split("\n"):
        if not path:
            continue
        if path not in v.index:
            bad[path] = "missing"
            continue
        try:
            models[path] = (v.index[path][0],) + shapes(v.read(path), rng)
        except Exception as e:
            bad[path] = repr(e)
            continue
        mats |= {vf.norm(s[1], "materials") for s in models[path][1] if s[1].lower().endswith((".bgsm", ".bgem"))}
        for row in models[path][2].values():
            for j, t in enumerate(row):
                if t:
                    texs.setdefault(vf.norm(t, "textures"), set()).add(j)
    say(len(models), "models,", len(bad), "not read")
    for row in swaps.values():
        mats |= {vf.norm(x, "materials") for s, x in row if s == "SNAM" and x and "weapon" in x.lower() + "weapon"}
    material = {}
    first = set(mats)
    for m in sorted(mats):
        if m in v.index:
            try:
                material[m] = (v.index[m][0], v.read(m))
            except Exception as e:
                bad[m] = repr(e)
        else:
            bad[m] = "missing"
    used = set()
    for path, x in models.items():
        used |= {vf.norm(s[1], "materials") for s in x[1] if s[1]}
    relevant = {t for k, (r, ps) in uses.items() for t in [x[2] for x in ps] + [x[1] for x in r if x[0] in ("MODS", "MO4S")]}
    for k in relevant:
        used |= {vf.norm(x, "materials") for s, x in swaps.get(k, ()) if s == "SNAM" and x}
    material = {m: x for m, x in material.items() if m in used}
    for m, (label, raw) in material.items():
        try:
            for slot, t in vf.material_refs(raw):
                texs.setdefault(vf.norm(t, "textures"), set()).add(slot)
        except Exception as e:
            bad[m] = repr(e)
    say(len(material), "materials,", len(texs), "textures")
    reader, info = Textures(v), {}
    skip = {"envmap", "wrinkle", "innerlayer", "displacement", "flow", "distance", "lighting"}
    with zipfile.ZipFile(os.path.join(a.out, "small.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for t in sorted(texs):
            if t not in v.index:
                bad[t] = "missing"
                continue
            try:
                color = texs[t] & {"diffuse", 0}
                w, h, mips, fmt, size, small = reader.get(t, 256 if color else 128)
                info[t] = (v.index[t][0], w, h, mips, fmt, size, sorted(map(str, texs[t])))
                if small and not (texs[t] <= skip):
                    z.writestr(t, small)
            except Exception as e:
                bad[t] = repr(e)
    pickle.dump(dict(models=models, materials=material, textures=info, swaps=swaps, uses=uses, bad=bad), open(os.path.join(a.out, "raw.pkl"), "wb"), 4)
    with zipfile.ZipFile(os.path.join(a.out, "raw.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(a.out, "raw.pkl"), "raw.pkl")
    os.remove(os.path.join(a.out, "raw.pkl"))
    if a.keep:
        wanted, extra = [m for m in open(a.keep, encoding="utf-8").read().split("\n") if m in models], set()
        z = room = None
        count = 0

        def keep(name, data):
            """Into the current zip; a new one is started every 700 MB of input, so each stays small enough to hand over."""
            nonlocal z, room, count
            if z is None or room < 0:
                if z:
                    z.close()
                count += 1
                z, room = zipfile.ZipFile(os.path.join(a.out, f"assets-{count}.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=1), 700e6
            z.writestr(name, data)
            room -= len(data)

        for m in wanted:
            keep(m, v.read(m))
            for s in models[m][1]:
                k = vf.norm(s[1], "materials") if s[1] else ""
                if k in material:
                    try:
                        extra |= {vf.norm(t, "textures") for slot, t in vf.material_refs(material[k][1]) if slot in ("diffuse", "specular", "normal")}
                    except Exception:
                        pass
            for row in models[m][2].values():
                extra |= {vf.norm(t, "textures") for t in row[:2] + row[7:8] if t}
        for t in sorted(extra):
            if t in info:
                small = reader.get(t, 1024)[5]
                if small:
                    keep(t, small)
        if z:
            z.close()
        say(len(wanted), "models and", len(extra), "textures kept whole")
    say(len(info), "textures read,", len(bad), "missing or unreadable;",
        {f: round(os.path.getsize(os.path.join(a.out, f)) / 1e6, 1) for f in os.listdir(a.out)}, "MB")


if __name__ == "__main__":
    main()
