"""Combine the archives of several mods into one pair that loads with our plugin.

    python archives.py plan  <MO2 folder> <profile> <game Data folder> <work folder> <visuals.txt> <load before this plugin>
    python archives.py build <work folder> <out>
    python archives.py check <work folder> <out>

plan sorts the archives of the merged plugins: big ones (see BIG) keep their file and load from the INI under a shorter name,
the rest goes into "IronManVisuals - Main.ba2" and "IronManVisuals - Textures.ba2". It works out which file would win then, and
adds the few that would change to our own archives, which load late enough. build copies the packed blocks as they are, nothing
is packed again. check compares the contents of every file with its source.
"""
import json, os, pickle, struct, sys, zlib
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "archive-conflicts"), str(Path(__file__).resolve().parent)]
import conflicts as c

NAME = "IronManVisuals"
# archive stem -> short name for the INI
BIG = {"base + dlc facegen - bdfpv": "FaceGen", "assetshalfface": "Halfface", "assetst6m": "T6M", "assetsalphaccca": "Alphaccca",
       "assetsbcod": "BCOD", "assetsasxas": "asXas", "assetssalient": "Salient", "assetsdak": "DakAll", "assetsslavic": "Slavic",
       "assetspainter": "Painter", "assetsc1ph3rr": "C1ph3rr", "assetsfx0x01": "FX0x01", "assetsglorious": "Glorious",
       "assetsutherien": "Utherien"}
COPY = 1 << 24


def file_name(source):
    return Path(source["path"]).name.lower()


def plan(mo, prof, data, work, listing, before):
    work.mkdir(parents=True, exist_ok=True)
    order, archives, found = c.scan([mo / "mods"], prof, data)
    stems = {l.strip().rsplit(".", 1)[0].lower() for l in open(listing, encoding="utf-8") if l.strip()}
    stem = lambda a: a.rsplit(" - ", 1)[0]
    ours = [a for a in order if stem(a) in stems]
    big = [a for a in ours if stem(a) in BIG]
    small = [a for a in ours if stem(a) not in BIG]
    rest = [a for a in order if a not in ours]
    after = rest.index("dlcrobot - main.ba2")
    plugins = [l[1:].strip().lower() for l in (prof / "plugins.txt").read_text(encoding="utf-8-sig").splitlines() if l.startswith("*")]
    late = {p.rsplit(".", 1)[0] for p in plugins[plugins.index(before.lower()):]}
    at = next(i for i, a in enumerate(rest) if stem(a) in late)
    then = rest[:after] + big + rest[after:at] + small + rest[at:]
    place = {a: i for i, a in enumerate(then)}
    change = []
    for name, sources in found.items():
        if sources[0].get("loose") or len(sources) < 2:
            continue
        w = max(sources, key=lambda s: place[file_name(s)])
        if w is not sources[0] and c.contents(w, name) != c.contents(sources[0], name):
            change.append((name, file_name(sources[0]), file_name(w)))
    size = lambda names: sum(os.path.getsize(archives[a]["path"]) for a in names)
    print(f"{len(big)} archives go to the INI ({size(big)/1e9:.1f} GB), {len(small)} are combined ({size(small)/1e9:.1f} GB) before {rest[at]}")
    for kind in ("main", "textures"):
        names = [BIG[stem(a)] + ("-M.ba2" if kind == "main" else "-T.ba2") for a in big if a.endswith(kind + ".ba2")]
        print(kind, len(names), "names,", len(",".join(names)) + 1, "characters")
    print(len(change), "files of the big archives are copied into ours, so that they still win")
    pickle.dump(dict(small=[archives[a] for a in small], big=[(a, archives[a]["path"], BIG[stem(a)]) for a in big],
                     extra=[(n, archives[a]) for n, a, w in change]), open(work / "archives.pkl", "wb"))


def entries(path):
    """[(name as spelled, 24 or 36 byte head, [chunk heads], [(offset, length)])] and the kind"""
    with open(path, "rb") as f:
        magic, version, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
        assert magic == b"BTDX" and version in (1, 7, 8), (path, version)
        table = f.read(names_at - 24 if count * 36 > names_at else min(names_at - 24, count * 36 if kind == b"GNRL" else count * 24 * 16))
        f.seek(names_at)
        names = f.read()
    out, at, n = [], 0, 0
    for _ in range(count):
        size = struct.unpack_from("<H", names, n)[0]
        name = names[n + 2:n + 2 + size]
        n += 2 + size
        if kind == b"GNRL":
            head = table[at:at + 36]
            offset, packed, full = struct.unpack_from("<QII", head, 16)
            out.append((name, head, [], [(offset, packed or full)]))
            at += 36
        else:
            head = table[at:at + 24]
            chunks = [table[at + 24 + 24 * i:at + 48 + 24 * i] for i in range(head[13])]
            out.append((name, head, chunks, [(o, p or u) for o, p, u in (struct.unpack_from("<QII", x) for x in chunks)]))
            at += 24 + 24 * head[13]
    return kind, out


def sources(data, kind):
    """{file: the archive it comes from}"""
    want = {}
    for a in data["small"]:
        if entries(a["path"])[0] == kind:
            want.update({n: a for n in a["files"]})          # the later one wins, as in the game
    for n, a in data["extra"]:
        if (a["files"][n][0] == "GNRL") == (kind == b"GNRL"):
            want[n] = a
    return want


def low(name):
    return name.decode("cp1252").replace("\\", "/").lower()


def build(work, out):
    out.mkdir(parents=True, exist_ok=True)
    data = pickle.load(open(work / "archives.pkl", "rb"))
    for kind, end in ((b"GNRL", "Main"), (b"DX10", "Textures")):
        want = sources(data, kind)
        pick = {}
        for a in {id(a): a for a in want.values()}.values():
            for e in entries(a["path"])[1]:
                if want.get(low(e[0])) is a:
                    pick[low(e[0])] = (a["path"], *e)
        rows = sorted(pick.values(), key=lambda r: (r[0], r[4][0][0] if r[4] else 0))
        heads = sum(len(r[2]) + sum(map(len, r[3])) for r in rows)
        table, files = [], {}
        target = out / f"{NAME} - {end}.ba2"
        with open(target, "wb") as f:
            f.write(bytes(24 + heads))
            for path, name, head, chunks, blocks in rows:
                g = files.get(path) or files.setdefault(path, open(path, "rb"))
                new = []
                for offset, size in blocks:
                    g.seek(offset)
                    new.append(f.tell())
                    while size:
                        part = g.read(min(size, COPY))
                        assert part, path
                        f.write(part)
                        size -= len(part)
                if kind == b"GNRL":
                    table.append(head[:16] + struct.pack("<Q", new[0]) + head[24:])
                else:
                    table.append(head + b"".join(struct.pack("<Q", o) + x[8:] for o, x in zip(new, chunks)))
            names_at = f.tell()
            f.write(b"".join(struct.pack("<H", len(r[1])) + r[1] for r in rows))
            f.seek(0)
            f.write(struct.pack("<4sI4sIQ", b"BTDX", 1, kind, len(rows), names_at) + b"".join(table))
        print(target.name, len(rows), "files", target.stat().st_size, "bytes")


def check(work, out):
    data = pickle.load(open(work / "archives.pkl", "rb"))
    bad = 0
    for kind, end in ((b"GNRL", "Main"), (b"DX10", "Textures")):
        want = sources(data, kind)
        path = out / f"{NAME} - {end}.ba2"
        here = {"path": str(path), "files": c.read_archive(path)}
        bad += set(want) != set(here["files"])
        heads = {low(e[0]): e for e in entries(path)[1]}
        for a in {id(a): a for a in want.values()}.values():
            theirs = {low(e[0]): e for e in entries(a["path"])[1]}
            for n in a["files"]:
                if want.get(n) is a:
                    x, y = theirs[n], heads[n]
                    plain = lambda e: (e[1][:16] + e[1][24:], [z[8:] for z in e[2]]) if kind == b"GNRL" else (e[1], [z[8:] for z in e[2]])
                    bad += plain(x) != plain(y) or c.contents(a, n) != c.contents(here, n)
        print(end, len(want), "files compared, faults so far", bad)
    sys.exit(bool(bad))


if __name__ == "__main__":
    what, *a = sys.argv[1:]
    {"plan": lambda: plan(*map(Path, a[:5]), a[5]), "build": lambda: build(*map(Path, a)), "check": lambda: check(*map(Path, a))}[what]()
