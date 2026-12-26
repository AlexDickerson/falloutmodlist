"""Builds IronManAttachmentNames.esp from the live-plugin snapshot in one go, checks it and puts it in "ready <MD5>".

python3 rebuild.py --root "<Stream Work>"
python3 rebuild.py --root "<Stream Work>" --with "<a newer IronManSights.esp>"     (repeat --with for each plugin of the round)

--root holds _live-plugins, B/Data (the base game's master files) and Attachment Names/strings.tgz (their string tables).
Writes nothing unless every check passes. Takes one to three minutes and 1.5 GB of memory, so it needs no heavy slot."""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ME = "IronManAttachmentNames.esp"
GUNS = "IronManGunNames.esp"
TESTGUNS = "IronManGunNamesGearTest.esp"     # test only, goes in and out with Gear Test
KEEP = {b"OMOD", b"WEAP", b"KYWD", b"COBJ", b"LVLI", b"MISC", b"INNR", b"CONT", b"NPC_", b"FLST", b"AMMO"}
MASTERS = "Fallout4.esm DLCRobot.esm DLCworkshop01.esm DLCCoast.esm DLCNukaWorld.esm".split()
OURS = ["AttachmentBalance.esp", "IronManWeaponNames.esp", "IronManAttachments.esp", "IronManSights.esp", "IronManSharedParts.esp",
        "IronManSharedFurniture.esp", "IronManSharedPistols.esp", "IronManSharedAK.esp"]
LATER = ["IronManNoLegendaries.esp"]     # loads after ours and copies names from it, so it is never a source
HERE = Path(__file__).resolve().parent


def slim(source, target):
    """Copies the header and the groups in KEEP."""
    with open(source, "rb") as f, open(target, "wb") as out:
        head = f.read(24)
        size = struct.unpack_from("<I", head, 4)[0]
        out.write(head + f.read(size))
        at, end = 24 + size, os.path.getsize(source)
        while at < end:
            f.seek(at)
            group = f.read(24)
            size = struct.unpack_from("<I", group, 4)[0]
            if size < 24:
                sys.exit(f"{source}: a group of {size} bytes at {at}. The file is damaged.")
            if group[8:12] in KEEP:
                out.write(group + f.read(size - 24))
            at += size


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--root", type=Path, required=True)
    ask.add_argument("--with", dest="newer", type=Path, action="append", default=[], help="a plugin to use in place of the snapshot's, or a new one, which then loads after IronManSharedAK.esp")
    a = ask.parse_args()
    live, folder = a.root / "_live-plugins", a.root / "Attachment Names"
    plugins = {p.name.lower(): p for p in live.iterdir() if p.suffix.lower() in (".esp", ".esm", ".esl")}
    added = []          # new ones load after the last of OURS
    for p in a.newer:
        if p.name.lower() not in plugins:
            added.append(p.name)
        plugins[p.name.lower()] = p
    for name in (ME, GUNS, TESTGUNS):             # never copy from our own last builds
        plugins.pop(name.lower(), None)
    later = [p for p in (plugins.pop(n.lower(), None) for n in LATER) if p]     # sources for gun names only
    with tempfile.TemporaryDirectory(prefix="attachment-names-") as work:
        work = Path(work)
        for name in ("slim", "str", "pass", "names"):
            (work / name).mkdir()
        for p in [a.root / "B" / "Data" / m for m in MASTERS] + list(plugins.values()):
            slim(p, work / "slim" / p.name)
        for name in ("plugins.txt", "loadorder.txt"):
            # without our own plugin, which may be installed already
            lines = (live / name).read_text(encoding="utf-8-sig").splitlines()
            lines = [x for x in lines if x.lstrip("*").strip().lower() not in (ME.lower(), GUNS.lower(), TESTGUNS.lower())]
            last = [x.lstrip("*").strip().lower() for x in lines].index(OURS[-1].lower()) + 1
            star = "*" if name == "plugins.txt" else ""
            lines[last:last] = [star + x for x in added]
            (work / "slim" / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        with tarfile.open(folder / "strings.tgz") as t:
            for m in t.getmembers():
                if m.isfile():
                    (work / "str" / Path(m.name).name).write_bytes(t.extractfile(m).read())
        for name in ("ap.py", "fit.py", "cls.py", "cat.py"):
            shutil.copy(HERE.parent / "attachment-pass" / name, work / "pass")
        for p in HERE.iterdir():
            if p.suffix in (".py", ".tsv"):
                shutil.copy(p, work if p.name in ("lib.py", "omod.py") else work / "names")
        env = dict(os.environ, ATTACHMENT_WORK=str(work), PYTHONUTF8="1")
        for step in ("names", "build", "check", "gunnames"):
            if step == "gunnames":      # guns are copied by the later plugins too
                for p in later:
                    slim(p, work / "slim" / p.name)
                for p in (work / "pass").glob("*.pkl"):
                    p.unlink()
            r = subprocess.run([sys.executable, f"{step}.py"], cwd=work / "names", env=env, capture_output=True, text=True, encoding="utf-8")
            told = [x for x in r.stdout.splitlines() if x.startswith(("missing", "parts", "bad", "masters", "{", "empty", "words", "guns", "IronMan"))]
            print("\n".join(x[:300] for x in told), flush=True)
            if r.returncode:
                sys.exit(f"{step}.py failed, nothing written:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        built = work / "names" / ME
        sum_ = md5(built)
        ready = folder / f"ready {sum_[:8]} guns {md5(work / 'names' / GUNS)[:8]}"
        ready.mkdir(exist_ok=True)
        (ready / ME).write_bytes(built.read_bytes())
        guns = work / "names" / GUNS
        (ready / GUNS).write_bytes(guns.read_bytes())
        test = work / "names" / TESTGUNS
        (ready / TESTGUNS).write_bytes(test.read_bytes())
        lines = [f"{ME}\t{built.stat().st_size}\t{sum_}", f"{GUNS}\t{guns.stat().st_size}\t{md5(guns)}", f"{TESTGUNS}\t{test.stat().st_size}\t{md5(test)}", "", "Built from:"] + [f"{plugins[n.lower()].name}\t{md5(plugins[n.lower()])}" for n in dict.fromkeys(OURS + ["IronManSharedOthers.esp"] + [p.name for p in a.newer]) if n.lower() in plugins] + [f"{p.name}\t{md5(p)}" for p in later]
        (ready / "built-from.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if md5(ready / ME) != sum_:
            sys.exit(f"The copy in {ready} differs from what was built.")
    print("\n".join(lines) + f"\n\nReady: {ready}")


if __name__ == "__main__":
    main()
