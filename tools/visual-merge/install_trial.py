"""Add the merged plugin and a profile that uses it. Changes no existing profile, mod or file.

    python install_trial.py <MO2 folder> <ready folder>

Close Mod Organizer first. The big archives get a second name through hard links, so nothing is copied or moved.
Undo: delete the two mods and the profile.
"""
import hashlib, os, shutil, sys
from pathlib import Path
mo, ready = map(Path, sys.argv[1:])
mods, base, new = mo / "mods", mo / "profiles/New Features", mo / "profiles/Merged Visuals Trial"
visuals, links = mods / "Iron Man - Visuals", mods / "Iron Man - Visual Archives"
rows = [l.split("\t") for l in (ready / "renames.tsv").read_text(encoding="utf-8").splitlines()[1:]]
for p in (visuals, links, new): assert not p.exists(), f"{p} exists already"
for old, _ in rows: assert (mo / old).is_file(), old
made = (ready / "made-from.txt").read_text().split()
now = [hashlib.md5((base / f).read_bytes()).hexdigest() for f in ("modlist.txt", "plugins.txt", "fallout4custom.ini")]
assert made == now, "New Features has changed since: run trial.py again, then this"
shutil.copytree(ready / "mods/Iron Man - Visuals", visuals)
links.mkdir()
for old, name in rows: os.link(mo / old, links / name)
shutil.copytree(base, new, ignore=shutil.ignore_patterns("saves"))
for f in (ready / "profile").iterdir(): shutil.copyfile(f, new / f.name)
print("done:", visuals.name, "|", len(rows), "links |", new.name)
