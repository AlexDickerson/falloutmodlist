"""Packs a finished build into the files of a public release.

  python ci/release.py <tag> <commit>    reads dist/, writes release/
  python ci/release.py bundle            adds the data files to the DLLs in dist/

release/assets/ holds what gets published: one zip per plugin, laid out as an MO2 mod, the source of all of them
and SHA256SUMS.txt. release/dlls/ holds the DLLs on their own, so that each can be signed and checked after it is
installed. release/notes.md is the text of the release.

A plugin is left out when the table in README.md says "No, ..." or "Trial, ..." for it.
"""
import filecmp
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # f4se/
REPO = "AlexDickerson/falloutmodlist"
# Data that several plugins read, by the shared header that reads it. Only one plugin's folder holds each.
SHARED_DATA = {"GunFamilies.h": "gunplay/bullet-time/data/GunFamilies", "GunParts.h": "visuals/muzzle-flash/data/GunParts"}
LEGAL = ["LICENSE", "EXCEPTIONS", "THIRD-PARTY-NOTICES.md"]


def read_table():
    """{folder: (purpose, status)} from the plugin table in README.md."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| \[([\w-]+)\]\(plugins/[\w-]+\) \| (.*?) \| (.*?) \|$", text, re.M)
    return {name: (purpose, status) for name, purpose, status in rows}


def read_plugin(folder):
    script = (folder / "xmake.lua").read_text(encoding="utf-8")
    dll = next(t for t in re.findall(r'^target\("(\w+)"', script, re.M) if not t.endswith("Tests"))
    version = re.search(r'set_version\("([\d.]+)"\)', script).group(1)
    return dll, version


def data_folders(folder):
    # A DLL with several features has a folder for each, with its own data.
    found = [path for path in sorted([*folder.glob("data/*"), *folder.glob("*/data/*")]) if path.is_dir()]
    source = "".join(f.read_text(encoding="utf-8") for f in folder.rglob("*") if f.suffix in (".h", ".cpp") and "src" in f.relative_to(folder).parts)
    for header, data in SHARED_DATA.items():
        if re.search(rf'#include [<"]{re.escape(header)}[>"]', source):
            path = ROOT / "plugins" / data
            if not path.is_dir():
                raise SystemExit(f"{path} is missing")
            if path not in found:
                found.append(path)
    return found


def data_files(folders):
    """{name in the mod: path on disk} for these data folders together."""
    files = {}
    for data in folders:
        for path in data.rglob("*"):
            if path.is_file():
                name = path.relative_to(data).as_posix()
                if not filecmp.cmp(files.setdefault(name, path), path, shallow=False):
                    raise SystemExit(f"{files[name]} and {path} would be the same file in the mod")
    return files


def bundle():
    """Puts the data files into dist/: one MO2 mod per DLL, and one for each list that several DLLs read."""
    shared = {ROOT / "plugins" / data for data in SHARED_DATA.values()}
    mods = {path.name: [path] for path in shared}
    for script in ROOT.glob("plugins/*/xmake.lua"):
        mods[read_plugin(script.parent)[0]] = [path for path in data_folders(script.parent) if path not in shared]
    for mod, folders in mods.items():
        for name, path in data_files(folders).items():
            target = ROOT / "dist" / mod / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def write_zip(target, files):
    """files: {name in the zip: path on disk}"""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in sorted(files.items()):
            archive.write(path, name)


def committed(folder, *paths):
    """Every committed file under these paths, going into submodules."""
    listed = subprocess.run(["git", "ls-files", "-s", "-z", "--", *paths], cwd=folder, check=True,
                            capture_output=True, encoding="utf-8").stdout
    for entry in filter(None, listed.split("\0")):
        details, name = entry.split("\t", 1)
        path = folder / name
        if not details.startswith("160000"):
            yield path
        elif (path / ".git").exists():
            yield from committed(path)
        else:
            raise SystemExit(f"the submodule {path} is not checked out")


def source_files():
    """What goes into the DLLs, with the submodules. GitHub's own source zips leave those out."""
    repo = ROOT.parent
    return {path.relative_to(repo).as_posix(): path
            for path in committed(repo, "f4se", ".github/workflows/f4se-plugins.yml") if path.is_file()}


def main(tag, commit):
    out = ROOT / "release"
    shutil.rmtree(out, ignore_errors=True)
    assets, dlls = out / "assets", out / "dlls"
    assets.mkdir(parents=True)
    dlls.mkdir()
    table, released = read_table(), []
    for folder in sorted(path.parent for path in ROOT.glob("plugins/*/xmake.lua")):
        if folder.name not in table:
            raise SystemExit(f"README.md has no table row for {folder.name}, so it is unknown whether to release it")
        purpose, status = table[folder.name]
        if status.startswith(("No,", "Trial")):
            continue
        dll, version = read_plugin(folder)
        files = data_files(data_folders(folder))
        for suffix in (".dll", ".pdb"):
            built = ROOT / "dist" / dll / "F4SE/Plugins" / (dll + suffix)
            if not built.is_file():
                raise SystemExit(f"{built} is missing")
            files[f"F4SE/Plugins/{dll}{suffix}"] = built
        shutil.copy2(ROOT / "dist" / dll / "F4SE/Plugins" / f"{dll}.dll", dlls)
        for name in LEGAL:
            files[f"Docs/{dll}/{name}"] = ROOT / name
        write_zip(assets / f"{dll}-{version}.zip", files)
        released.append((dll, version, purpose, status))

    write_zip(assets / f"source-{commit[:7]}.zip", source_files())
    sums = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"
            for path in sorted([*assets.iterdir(), *dlls.iterdir()])]
    (assets / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")

    rows = "\n".join(f"| {dll} | {version} | {purpose} | {status} |" for dll, version, purpose, status in released)
    (out / "notes.md").write_text(f"""For Fallout 4 1.10.163 with F4SE 0.6.23. These are test builds: check the status column.

Install a zip as a mod in Mod Organizer 2. Plugins also need Address Library for F4SE Plugins. Settings menus need MCM, and some screens need PrismaUI. Some plugins work through another one, or go with an ESP that is not in this release, as their description says.

| Plugin | Version | What it does | In the released list |
| --- | --- | --- | --- |
{rows}

## Check a download

Every zip and DLL here is signed by GitHub Actions as built from commit {commit} of this repository. With the [GitHub CLI](https://cli.github.com):

```
gh attestation verify <file> --repo {REPO}
```

SHA256SUMS.txt lists the hash of each zip and DLL.

## Source and license

GPL-3.0 with a modding exception. The source, with its submodules, is in source-{commit[:7]}.zip.
""", encoding="utf-8")
    print(f"{tag}: {len(released)} plugins: {', '.join(dll for dll, *_ in released)}")


if __name__ == "__main__":
    if sys.argv[1:] == ["bundle"]:
        bundle()
    else:
        main(*sys.argv[1:])
