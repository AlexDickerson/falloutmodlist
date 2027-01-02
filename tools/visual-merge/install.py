"""Put the merged visual plugin into the main profiles and take the mods it replaces out of Mod Organizer.

    python install.py <MO2 folder> <sources folder> <backup folder> [--do]

Without --do it only says what it would do. Close Mod Organizer first. The two mods of install_trial.py must be there.
- The profiles New Features and AI Tests: merged plugin in, old plugins out, archive lines added.
- A mod of which nothing but merged plugins and archives is left moves to <sources folder>, which must lie outside the MO2 folder.
  Of any other mod only those files move. Nothing is deleted.
- The trial profile moves to the backup, where the changed files are copied first. moves.tsv there lists every move, for undo.
"""
import hashlib, os, pickle, re, shutil, sys
from pathlib import Path

do = "--do" in sys.argv
mo, store, backup = map(Path, [a for a in sys.argv[1:] if a != "--do"])
here = Path(__file__).resolve().parent
ESP, MOD, BIG = "IronManVisuals.esp", "Iron Man - Visuals", "Iron Man - Visual Archives"
CREDITS = "F4SE/Plugins/IronMan_ModCredits.txt"
HOME = "Iron Man - New Guns Lists"
# files that the merged mod has under another name or in a newer version
REPLACED = {"f4se/plugins/f4ee/skin/hipolyfaces.esp/skin.json", "f4se/plugins/f4ee/tints/hipolyfaces.esp/categories.json",
            "f4se/plugins/f4ee/tints/hipolyfaces.esp/templates.json", "mcm/config/hipolyfaces/config.json"}
mods, profiles = mo / "mods", [mo / "profiles" / p for p in ("New Features", "AI Tests")]
trial = mo / "profiles/Merged Visuals Trial"
names = [l.strip() for l in open(here / "visuals.txt", encoding="utf-8") if l.strip()]
sources = {n.lower() for n in names}
stems = {n.rsplit(".", 1)[0] for n in sources}
md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()
assert not store.resolve().is_relative_to(mo.resolve()), "the sources folder must lie outside the MO2 folder"
assert not backup.exists() and (mods / MOD / ESP).is_file() and (mods / BIG).is_dir()
links = {f.name for f in (mods / BIG).iterdir()}
ORDER = [l.split("\t")[1] for l in (here.parent / "ready/renames.tsv").read_text(encoding="utf-8").splitlines()[1:]]
assert links == set(ORDER) and len(ORDER) == 28


def merged(rel):
    low = rel.lower()
    return low in sources or "/" not in low and low.endswith(".ba2") and low.rsplit(" - ", 1)[0] in stems


# --- what moves
whole, part = [], []
for folder in sorted(p for p in mods.iterdir() if p.is_dir()):
    top = [f.name for f in folder.iterdir()]
    if folder.name in (MOD, BIG) or not any(merged(n) for n in top):
        continue
    files = [f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()]
    left = [f for f in files if not merged(f) and f.lower() != "meta.ini" and not f.lower().startswith("optional/")
            and not (folder.name.startswith("HiPoly Faces") and f.lower() in REPLACED)]
    (part if left else whole).append((folder.name, [f for f in files if f not in left and f.lower() != "meta.ini"]))
found = {f.lower() for _, fs in whole + part for f in fs}
assert sources <= found, sources - found
gone = {m for m, _ in whole}

# --- the lists
new = {}
for prof in profiles:
    def lines(f):
        t = (prof / f).read_bytes().decode("utf-8-sig")
        end = "\r\n" if "\r\n" in t else "\n"
        return t.split(end), end
    for f in ("plugins.txt", "loadorder.txt"):
        old, end = lines(f)
        out = []
        for l in old:
            name = l.lstrip("*").strip().lower()
            if name in sources or name == ESP.lower():
                continue
            if name == "cbbe.esp":
                out.append("*" * (f == "plugins.txt") + ESP)
            out.append(l)
        assert len([l for l in out if l.lstrip("*") == ESP]) == 1, (prof.name, f)
        new[prof / f] = end.join(out).encode()
    old, end = lines("modlist.txt")
    out = [l for l in old if l[1:] not in gone | {MOD, BIG}]
    out[1:1] = ["+" + MOD, "+" + BIG]
    new[prof / "modlist.txt"] = end.join(out).encode()
    t = (prof / "fallout4custom.ini").read_bytes().decode("cp1252")
    for key, tail in (("sResourceArchiveList2", "-M.ba2"), ("sResourceArchive2List", "-T.ba2")):
        m = re.search(rf"(?m)^{key}=([^\r\n]*)", t)
        have = [a.strip() for a in m[1].split(",") if a.strip()]
        have += [a for a in ORDER if a.endswith(tail) and a not in have]
        line = ",".join(have)
        assert len(line) <= 1023, f"{prof.name}: {key} is {len(line)} characters, the game cuts it at 1,023"
        t = t[:m.start(1)] + line + t[m.end(1):]
    new[prof / "fallout4custom.ini"] = t.encode("cp1252")
credits = mods / MOD / CREDITS
base = here.parent / "work/names-in" / CREDITS
if credits.exists():
    assert md5(mods / HOME / CREDITS) == md5(base), "the credits list has changed since: run names.py again"

print(len(whole), "mods leave Mod Organizer:", "; ".join(m for m, _ in whole))
print(len(part), "mods stay without the merged files:", "; ".join(f"{m} ({len(f)})" for m, f in part))
for f in new:
    print(f.relative_to(mo), md5(f), "->", hashlib.md5(new[f]).hexdigest())
preview = here.parent / "ready/main"
for f, data in new.items():
    (preview / f.parent.name).mkdir(parents=True, exist_ok=True)
    (preview / f.parent.name / f.name).write_bytes(data)
if not do:
    sys.exit("nothing changed; the new lists are in ready/main")

# --- do it
backup.mkdir(parents=True)
log = open(backup / "moves.tsv", "w", encoding="utf-8")


def move(a, b):
    assert not b.exists(), b
    b.parent.mkdir(parents=True, exist_ok=True)
    os.rename(a, b)                       # same drive: nothing is copied
    log.write(f"{a}\t{b}\n")
    log.flush()


for f in new:
    (backup / f.parent.name).mkdir(exist_ok=True)
    shutil.copy2(f, backup / f.parent.name / f.name)
if credits.exists():
    shutil.copy2(mods / HOME / CREDITS, backup / "IronMan_ModCredits.txt")
    shutil.copyfile(credits, mods / HOME / CREDITS)
    move(credits, backup / "trial IronMan_ModCredits.txt")
for m, _ in whole:
    move(mods / m, store / m)
for m, files in part:
    for f in files:
        move(mods / m / f, store / m / f)
    shutil.copy2(mods / m / "meta.ini", store / m / "meta.ini")
for f, data in new.items():
    f.write_bytes(data)
if trial.exists():
    move(trial, backup / trial.name)
print("done; undo: put the files in", backup, "back and reverse moves.tsv")
