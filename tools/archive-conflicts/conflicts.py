"""Which files does more than one source provide, who wins, and are the copies the same?

    python conflicts.py <MO2 folder> <profile folder> <game Data folder> <out folder> [--ini archives.txt]

Reads the lists inside the archives (BA2) and the names of loose files of every mod that is on. It opens the contents only of
files that several sources provide. Nothing is changed. <out folder> gets:

    conflicts.tsv    path, kind, winner, the others, in order
    pairs.tsv        who wins over whom, how many files that differ, examples
    order.txt        every archive in the order the game loads it
    changes.tsv      with --ini: files that would get another winner

kind is "same" (all copies equal), "different", "vanilla" (a mod replaces a file of the game) or "own" (within one mod).
--ini names archives, one a line, that the game would load from its INI instead of through a plugin.

The order is the game's: archives of the INI lists, then those of each plugin in load order. The later one wins, and a loose
file wins over every archive.
"""
import argparse, collections, configparser, hashlib, os, struct, sys, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LISTS = ("sResourceStartUpArchiveList", "sResourceArchiveList", "sResourceArchiveList2", "sResourceIndexFileList", "sResourceArchive2List")
BASE = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
SKIP_TOP = {"root", "fomod", ".git", "meta.ini"}
GAME = "Fallout 4"


def read_archive(path):
    """{path inside: (kind, details to read it, size of the contents)}"""
    with open(path, "rb") as f:
        magic, version, kind, count, names_at = struct.unpack("<4sI4sIQ", f.read(24))
        if magic != b"BTDX":
            raise ValueError(f"{path} is not a BA2 archive")
        table = f.read(count * 36 if kind == b"GNRL" else min(names_at - 24, count * 24 * 16))      # a texture has a few chunks
        f.seek(names_at)
        names = f.read()
    found, at, n = {}, 0, 0
    for _ in range(count):
        size = struct.unpack_from("<H", names, n)[0]
        name = names[n + 2:n + 2 + size].decode("cp1252").replace("\\", "/").lower()
        n += 2 + size
        if kind == b"GNRL":
            offset, packed, full = struct.unpack_from("<QII", table, at + 16)
            at += 36
            found[name] = ("GNRL", [(offset, packed, full)], full)
        else:
            chunks = table[at + 13]
            at += 24
            parts = [struct.unpack_from("<QII", table, at + 24 * i) for i in range(chunks)]
            at += 24 * chunks
            found[name] = ("DX10", parts, sum(p[2] for p in parts))
    return found


def contents(source, name):
    """Checksum of what the game gets. Of a texture the pixels, because an archive stores its header in another form."""
    path, entry = source["path"], source["files"][name]
    with open(path if entry else Path(path) / source["spelled"][name], "rb") as f:
        if not entry:
            data = f.read()
            if name.endswith(".dds") and data[:4] == b"DDS ":
                data = data[148 if data[84:88] == b"DX10" else 128:]
            return hashlib.md5(data).digest()
        h = hashlib.md5()
        for offset, packed, full in entry[1]:
            f.seek(offset)
            raw = f.read(packed or full)
            h.update(zlib.decompress(raw) if packed else raw)
        return h.digest()


def size_of(source, name):
    entry = source["files"][name]
    return entry[2] if entry else None


def mods_of(profile):
    """Mods that are on, the strongest first."""
    lines = (Path(profile) / "modlist.txt").read_text(encoding="utf-8-sig").splitlines()
    return [line[1:].strip() for line in lines if line.startswith("+")]


def ini_lists(profile):
    values = {}
    for file in ("fallout4.ini", "fallout4custom.ini"):        # the second has the last word
        reader = configparser.RawConfigParser(strict=False, allow_no_value=True)
        reader.read(Path(profile) / file, encoding="cp1252")
        for section in reader.sections():
            if section.lower() == "archive":
                values.update({k.lower(): v for k, v in reader.items(section)})
    return [a.strip() for name in LISTS for a in (values.get(name.lower()) or "").split(",") if a.strip()]


def loose(root, own_folder=True):
    """Names of the loose files below a folder, as the game sees them."""
    files, spelled = {}, {}
    for folder, dirs, names in os.walk(root):
        top = Path(folder) == Path(root)
        if top:
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_TOP]
        for name in names:
            low = name.lower()
            if low.endswith((".mohidden", ".ba2")) or top and (low in SKIP_TOP or low.endswith((".txt", ".md", ".pdf", ".png", ".jpg", ".url"))):
                continue
            rel = (Path(folder) / name).relative_to(root).as_posix()
            files[rel.lower()], spelled[rel.lower()] = None, rel
    return files, spelled


def load_order(archives, lists, plugins, extra=()):
    """Archives as the game loads them: {lower case name: ...} -> ordered names. extra: also from the INI, no plugin needed."""
    order = []
    for name in [*lists, *extra]:
        if name.lower() in archives and name.lower() not in order:
            order.append(name.lower())
    for plugin in plugins:
        stem = plugin.rsplit(".", 1)[0].lower()
        for end in (" - main.ba2", " - textures.ba2", " - voices_en.ba2"):
            if stem + end in archives and stem + end not in order:
                order.append(stem + end)
    return order


def winners(order, archives, loose_sources):
    """{path: sources, the winner first}"""
    found = collections.defaultdict(list)
    for source in loose_sources:                     # strongest first
        for name in source["files"]:
            found[name].append(source)
    for archive in reversed(order):
        for name in archives[archive]["files"]:
            found[name].append(archives[archive])
    return found


def label(source):
    return source["mod"] if source.get("loose") else f'{source["mod"]} [{Path(source["path"]).name}]'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("mo", "profile", "data", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--ini", type=Path)
    args = parser.parse_args()
    mods = mods_of(args.profile)
    roots = [("overwrite", args.mo / "overwrite")] + [(m, args.mo / "mods" / m) for m in mods]
    roots = [(m, r) for m, r in roots if r.is_dir()]

    paths = {}
    for mod, root in [*roots, (GAME, args.data)]:
        for file in root.glob("*.[bB][aA]2"):
            paths.setdefault(file.name.lower(), (mod, file))          # the strongest mod's copy is the one that loads
    plugins = [line[1:].strip() for line in (args.profile / "plugins.txt").read_text(encoding="utf-8-sig").splitlines() if line.startswith("*")]
    plugins = BASE + [p for p in plugins if p not in BASE]
    lists = ini_lists(args.profile)
    order = load_order(paths, lists, plugins)
    with ThreadPoolExecutor(12) as pool:
        names = list(dict.fromkeys(order))
        archives = {n: {"mod": paths[n][0], "path": str(paths[n][1]), "files": files} for n, files in zip(names, pool.map(lambda n: read_archive(paths[n][1]), names))}
        listed = list(pool.map(lambda r: loose(r[1]), roots))
    loose_sources = [{"mod": m, "path": str(r), "loose": True, "files": f, "spelled": s} for (m, r), (f, s) in zip(roots, listed)]
    found = winners(order, archives, loose_sources)
    several = {name: sources for name, sources in found.items() if len(sources) > 1}
    print(f"{len(mods)} mods on, {len(order)} archives loaded, {len(found)} files, {len(several)} of them from more than one source", flush=True)

    def judge(item):
        name, sources = item
        others = [s for s in sources if s["mod"] != GAME]
        if len(others) < 2:
            return "vanilla"
        sizes = {size_of(s, name) for s in others if size_of(s, name) is not None}
        different = len(sizes) > 1 or len({contents(s, name) for s in others}) > 1
        return "same" if not different else "own" if len({s["mod"] for s in others}) == 1 else "different"

    with ThreadPoolExecutor(12) as pool:
        kinds = dict(zip(several, pool.map(judge, several.items())))
    args.out.mkdir(parents=True, exist_ok=True)
    pairs = collections.defaultdict(list)
    with open(args.out / "conflicts.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("path\tkind\twinner\tothers\n")
        for name in sorted(several):
            sources = several[name]
            f.write("\t".join([name, kinds[name], label(sources[0]), " | ".join(map(label, sources[1:]))]) + "\n")
            if kinds[name] == "different":
                for loser in {label(s) for s in sources[1:] if s["mod"] not in (GAME, sources[0]["mod"])}:
                    pairs[label(sources[0]), loser].append(name)
    with open(args.out / "pairs.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("winner\tloses\tfiles\texamples\n")
        for (a, b), names in sorted(pairs.items(), key=lambda p: -len(p[1])):
            f.write(f'{a}\t{b}\t{len(names)}\t{", ".join(names[:4])}\n')
    (args.out / "order.txt").write_text("".join(f"{n}\t{archives[n]['mod']}\t{len(archives[n]['files'])}\n" for n in order), encoding="utf-8")
    print(dict(collections.Counter(kinds.values())))

    if args.ini:
        wanted = [line.strip() for line in args.ini.read_text(encoding="utf-8").splitlines() if line.strip()]
        gone = [n for n in wanted if n.lower() not in archives]
        if gone:
            sys.exit(f"not loaded today: {gone}")
        after = winners(load_order(paths, lists, plugins, wanted), archives, loose_sources)
        changed = 0
        with open(args.out / "changes.tsv", "w", encoding="utf-8", newline="\n") as f:
            f.write("path\tcontents\twinner now\twinner then\n")
            for name in sorted(several):
                a, b = found[name][0], after[name][0]
                if a is not b:
                    same = contents(a, name) == contents(b, name)
                    changed += not same
                    f.write(f'{name}\t{"same" if same else "different"}\t{label(a)}\t{label(b)}\n')
        print("files with other contents when those archives load from the INI:", changed)


if __name__ == "__main__":
    main()
