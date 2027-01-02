"""Add True Storms to IronManVisuals.esp, in two steps.

    python storms.py make <MO2 folder> <live plugins folder> <game Data folder> <work folder>
    python storms.py install <MO2 folder> <live plugins folder> <work folder> <sources folder> <backup folder> [--do]

make reads the live list and builds everything in <work folder>; it stops when a check fails. Run it on the list as it is at that
moment, because it also rewrites our own plugins that depend on True Storms. install puts each file in its home mod in the profiles
New Features and AI Tests, and moves the replaced mods out. Without --do it only says what it would do. Close Mod Organizer first.
"""
import csv, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

here = Path(__file__).resolve().parent
ESP, MOD = "IronManVisuals.esp", "Iron Man - Visuals"
LIST = here / "storms.txt"
names = [l.strip() for l in open(LIST, encoding="utf-8") if l.strip()]
gone = {n.lower() for n in names} - {ESP.lower()}
CREDITS, CODEX = "F4SE/Plugins/IronMan_ModCredits.txt", "PrismaUI_F4/views/FieldInventory/codexdata.js"
# changed files of other authors' mods go into our mod, which wins over theirs; our own lists go back to their home mods
OURS = ["MCM/Config/TrueStorms/config.json", "Scripts/M8rTrueStormsMCM.pex", "F4SE/Plugins/Addictol_SNCT.ini"]
md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()


def run(tool, *args):
    print(f"--- {tool} {args[0]}" if tool in ("archives.py", "names.py") else f"--- {tool}", flush=True)
    path = here / tool if (here / tool).exists() else here.parent / "gun-merge" / tool
    r = subprocess.run([sys.executable, "-B", str(path), *map(str, args)], text=True, capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if tool != "survey.py" or r.returncode or "MISSING" in r.stdout:
        print(r.stdout[-3000:])
    if r.returncode:
        sys.exit(r.stderr[-3000:] + f"\n{tool} failed: nothing live was changed")
    return r.stdout


def enabled(profile):
    return [l[1:].strip() for l in (profile / "modlist.txt").read_text(encoding="utf-8-sig").splitlines() if l.startswith("+")]


def home(mo, profile, rel):
    """The mod whose copy of a file the game uses."""
    return next(m for m in enabled(profile) if (mo / "mods" / m / rel).is_file())


def rows(build):
    return list(csv.DictReader(open(build / "ids.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))


def make(mo, live, data, work):
    prof, build = mo / "profiles/New Features", work / "build"
    active = [l[1:].strip() for l in (prof / "plugins.txt").read_text(encoding="utf-8-sig").splitlines() if l.startswith("*")]
    before = active[active.index(ESP) + 1]          # it keeps its place in the load order
    for d in ("names-in", "names-out", "ready"):
        if (work / d).exists():
            (work / "earlier").mkdir(exist_ok=True)
            os.rename(work / d, work / "earlier" / f"{d} {time.time():.0f}")
    build.mkdir(parents=True, exist_ok=True)
    ids = work / "ids.json"
    if not ids.exists():
        shutil.copyfile(here / "ids.json", ids)
    run("survey.py", live, prof, work / "survey.json")
    text = run("merge.py", live, prof, work / "survey.json", ids, build, LIST, before)
    run("check.py", live, prof, work / "survey.json", build, LIST)
    needy = re.findall(r"(?m)^relink afterwards: (\S.*?) \[", text)
    spelled = {f.name.lower(): f for f in live.iterdir()}
    for n in needy:
        out = run("relink.py", build, spelled[n], build / "relinked")
        assert "look at:" not in out, "a possible link that the tool doesn't know"
    run("names.py", "gather", mo, prof, build, work / "names-in")
    run("names.py", "remap", work / "names-in", build, work / "names-out")
    run("archives.py", "plan", mo, prof, data, work / "arc", LIST, before)
    run("archives.py", "build", work / "arc", build)
    run("archives.py", "check", work / "arc", build)

    ready, done = work / "ready", {}
    def put(mod, rel, source):
        to = ready / mod / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            to.write_bytes(source)
        else:
            try:
                os.link(source, to) if to.suffix == ".ba2" else shutil.copyfile(source, to)
            except OSError:          # a drive without hard links
                shutil.copyfile(source, to)
        done[f"{mod}/{rel}"] = md5(mo / "mods" / mod / rel) if (mo / "mods" / mod / rel).is_file() else None
    for f in (ESP, "IronManVisuals - Main.ba2", "IronManVisuals - Textures.ba2"):
        put(MOD, f, build / f)
    for n in needy:
        put(home(mo, prof, spelled[n].name), spelled[n].name, build / "relinked" / spelled[n].name)
    low = {f.relative_to(work / "names-out").as_posix().lower(): f for f in (work / "names-out").rglob("*") if f.is_file()}
    text = {rel: low.pop(rel.lower()).read_bytes() for rel in [*OURS, CREDITS, CODEX]}
    known = {"f4se/plugins/f4ee/skin/ironmanvisuals.esp/skin.json", "f4se/plugins/f4ee/tints/ironmanvisuals.esp/categories.json",
             "f4se/plugins/f4ee/tints/ironmanvisuals.esp/templates.json", "mcm/config/hipolyfaces/config.json"}
    for rel, f in low.items():
        if rel not in known and not rel.startswith("_"):
            sys.exit(f"{rel} names a merged plugin too: say where it goes")
    # the plugin's name alone: what the menu requires, and the heading of the sound list
    for rel, a, b in ((OURS[0], b'"pluginRequirements":["TrueStormsFO4.esm"]', b'"pluginRequirements":["IronManVisuals.esp"]'),):
        assert text[rel].count(a) == 1, rel
        text[rel] = text[rel].replace(a, b)
    new = {(r["plugin"].lower(), int(r["old"], 16)): r["new"] for r in rows(build)}
    m = re.search(rb"\[TrueStormsFO4\.esm\]((?:\r?\n[0-9A-Fa-f]{8} = [\d.]+)+)", text[OURS[2]])
    lines = re.sub(rb"([0-9A-Fa-f]{8}) =", lambda x: new["truestormsfo4.esm", int(x[1], 16)].rjust(8, "0").encode() + b" =", m[1])
    text[OURS[2]] = text[OURS[2]].replace(m[0], b"[IronManVisuals.esp]" + lines)
    # the encyclopedia's kill counts: {"plugin":{"page":"number number"}}
    old = (work / "names-in" / CODEX).read_bytes().decode("utf-8")
    def kills(m):
        plugin = m[1].lower()
        if plugin not in gone:
            return m[0]
        return '"ironmanvisuals.esp":' + re.sub(r"\b[0-9A-F]{6}\b", lambda x: new[plugin, int(x[0], 16)], m[2])
    codex = re.sub(r'"([^"{}]+\.es[mpl])":(\{[^{}]*\})', kills, old)
    assert codex.count('"ironmanvisuals.esp":') == 1 and not any(n in codex.lower() for n in gone), "the encyclopedia"
    text[CODEX] = codex.encode("utf-8")
    for rel, b in text.items():
        assert not any(n.encode() in b.lower() for n in gone), rel
        put(MOD if rel in OURS else home(mo, prof, rel), rel, b)
    json.dump(done, open(work / "made-from.json", "w"), indent=1)
    (work / "lists.txt").write_text(md5(prof / "plugins.txt"))
    print("ready:")
    for k in done:
        print(" ", k, md5(ready / k))


def install(mo, live, work, store, backup, do):
    mods, done = mo / "mods", json.load(open(work / "made-from.json"))
    for k, old in done.items():
        assert (md5(mods / k) if (mods / k).is_file() else None) == old, f"{k} has changed since: run make again"
    assert md5(mo / "profiles/New Features/plugins.txt") == (work / "lists.txt").read_text(), "the plugin list has changed since: run make again"
    assert not store.resolve().is_relative_to(mo.resolve()) and not backup.exists()
    lists, leave = {}, set()
    for name in ("New Features", "AI Tests"):
        prof = mo / "profiles" / name
        for f in ("plugins.txt", "loadorder.txt"):
            t = (prof / f).read_bytes().decode("utf-8-sig")
            end = "\r\n" if "\r\n" in t else "\n"
            rest = [l for l in t.split(end) if l.lstrip("*").strip().lower() not in gone]
            assert ESP in [l.lstrip("*") for l in rest], (name, f)
            lists[prof / f] = end.join(rest)
    whole = {}
    for folder in mods.iterdir():
        if folder.is_dir() and any(f.name.lower() in gone for f in folder.iterdir()):
            files = [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()]
            other = [f for f in files if f.lower() not in gone and f != "meta.ini" and not f.startswith("TrueStormsFO4 - ")]
            assert not other, (folder.name, other[:5])
            whole[folder.name] = files
    found = {f.lower() for fs in whole.values() for f in fs}
    assert gone <= found, gone - found
    for name in ("New Features", "AI Tests"):
        f = mo / "profiles" / name / "modlist.txt"
        t = f.read_bytes().decode("utf-8-sig")
        end = "\r\n" if "\r\n" in t else "\n"
        lists[f] = end.join(l for l in t.split(end) if l[1:] not in whole)
    print("files:", *done, sep="\n  ")
    print("leave Mod Organizer:", *whole, sep="\n  ")
    if not do:
        sys.exit("nothing changed")
    backup.mkdir(parents=True)
    with open(backup / "moves.tsv", "w", encoding="utf-8") as log:
        def move(a, b):
            assert not b.exists(), b
            b.parent.mkdir(parents=True, exist_ok=True)
            os.rename(a, b)
            log.write(f"{a}\t{b}\n")
            log.flush()
        for k, old in done.items():
            if old:
                move(mods / k, backup / "mods" / k)
            (mods / k).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / "ready" / k, mods / k)
        for m in whole:
            move(mods / m, store / m)
        for f, t in lists.items():
            (backup / f.parent.name).mkdir(exist_ok=True)
            shutil.copy2(f, backup / f.parent.name / f.name)
            f.write_bytes(t.encode())
    print("done. Undo: delete these files from the mods, reverse moves.tsv, put the lists back:", *done, sep="\n  ")


if __name__ == "__main__":
    what, *a = sys.argv[1:]
    do = "--do" in a
    a = [Path(x) for x in a if x != "--do"]
    make(*a) if what == "make" else install(*a, do)
