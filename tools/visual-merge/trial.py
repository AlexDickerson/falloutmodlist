"""Lay out the merged plugin as a Mod Organizer mod, and the changed lists of a profile that uses it.

    python trial.py <MO2 folder> <profile> <work folder> <build folder> <out>

<work folder> holds names-out (from names.py) and arc (from archives.py). <out> gets mods/Iron Man - Visuals, profile/ (lists and
INI), renames.tsv (big archives and their short names) and made-from.txt (checksums of the lists it started from).
"""
import hashlib, pickle, re, shutil, sys
from pathlib import Path

mo, prof, work, build, out = map(Path, sys.argv[1:])
sources = {l.strip().lower() for l in open(Path(__file__).with_name("visuals.txt"), encoding="utf-8") if l.strip()}
ESP = "IronManVisuals.esp"
mod, names = out / "mods" / "Iron Man - Visuals", work / "names-out"
mod.mkdir(parents=True, exist_ok=True)
for f in (ESP, "IronManVisuals - Main.ba2", "IronManVisuals - Textures.ba2"):
    shutil.copyfile(build / f, mod / f)
faces = next((mo / "mods").glob("HiPoly Faces REDUX*"))
for kind in ("Skin", "Tints"):                     # LooksMenu looks in a folder named after the plugin
    to = mod / "F4SE/Plugins/F4EE" / kind / ESP
    to.mkdir(parents=True, exist_ok=True)
    for f in (faces / "F4SE/Plugins/F4EE" / kind / "HiPolyFaces.esp").iterdir():
        changed = names / "F4SE/Plugins/F4EE" / kind / "HiPolyFaces.esp" / f.name
        shutil.copyfile(changed if changed.exists() else f, to / f.name)
config = (names / "MCM/Config/HiPolyFaces/config.json").read_bytes()
assert config.count(b'"HiPolyFaces.esp"') == 1
(mod / "MCM/Config/HiPolyFaces").mkdir(parents=True, exist_ok=True)
(mod / "MCM/Config/HiPolyFaces/config.json").write_bytes(config.replace(b'"HiPolyFaces.esp"', b'"' + ESP.encode() + b'"'))
shutil.copyfile(names / "F4SE/Plugins/IronMan_ModCredits.txt", mod / "F4SE/Plugins/IronMan_ModCredits.txt")

p = out / "profile"
p.mkdir(exist_ok=True)


def lines(f):
    t = (prof / f).read_bytes().decode("utf-8-sig")
    end = "\r\n" if "\r\n" in t else "\n"
    return t.split(end), end


for f in ("plugins.txt", "loadorder.txt"):
    old, end = lines(f)
    new = []
    for l in old:
        name = l.lstrip("*").strip().lower()
        if name in sources:
            continue
        if name == "cbbe.esp":
            new.append("*" * (f == "plugins.txt") + ESP)
        new.append(l)
    (p / f).write_bytes(end.join(new).encode())
old, end = lines("modlist.txt")
old[1:1] = ["+Iron Man - Visuals", "+Iron Man - Visual Archives"]
(p / "modlist.txt").write_bytes(end.join(old).encode())

big = pickle.load(open(work / "arc/archives.pkl", "rb"))["big"]
short = [(path, s + ("-M.ba2" if a.endswith("main.ba2") else "-T.ba2")) for a, path, s in big]
t = (prof / "fallout4custom.ini").read_bytes().decode("cp1252")
for key, tail in (("sResourceArchiveList2", "-M.ba2"), ("sResourceArchive2List", "-T.ba2")):
    add = ",".join(s for _, s in short if s.endswith(tail))
    t, n = re.subn(rf"(?m)^({key}=[^\r\n]*)", lambda m: m[1].rstrip(", ") + "," + add, t)
    assert n == 1 and len(re.search(rf"(?m)^{key}=([^\r\n]*)", t)[1]) <= 1023, f"{key} is too long: the game cuts it"
(p / "fallout4custom.ini").write_bytes(t.encode("cp1252"))
with open(out / "renames.tsv", "w", encoding="utf-8", newline="\n") as f:
    f.write("archive\tname in Iron Man - Visual Archives\n")
    for path, s in short:
        f.write(f"mods/{Path(path).parent.name}/{Path(path).name}\t{s}\n")
(out / "made-from.txt").write_text("\n".join(hashlib.md5((prof / f).read_bytes()).hexdigest() for f in ("modlist.txt", "plugins.txt", "fallout4custom.ini")))
