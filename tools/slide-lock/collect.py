"""Copies the empty reload animations of the installed guns out of the mod list, for build.py. Only reads the list.

python -B collect.py <folders.txt> <MO2 folder> <game Data folder> <profile> <new folder>

folders.txt has the animation folders below _1stperson/animations, one per line."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "missing-assets"))
import esp
import files


def main(wanted, mo2, data, profile, out):
    names = [line.strip().lower() for line in open(wanted, encoding="utf-8") if line.strip()]
    plugins, _ = esp.load_order(mo2, data, profile)
    installed = files.Files(mo2, data, profile, [plugin.name for plugin in plugins])
    out, copied = pathlib.Path(out), 0
    out.mkdir(parents=True)
    for name in names:
        path = f"meshes/actors/character/_1stperson/animations/{name}/wpnreload.hkx"
        if path not in installed.index:
            print("not in the list:", name)
            continue
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(installed.read(path))
        copied += 1
    print(copied, "of", len(names), "copied")


if __name__ == "__main__":
    main(*sys.argv[1:])
