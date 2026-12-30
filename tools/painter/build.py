"""Painted map to plugin: the generators fill the map, then tools/sites writes it.

    python build.py --data <game Data folder> --template <vanilla terrain .BTR> [--lodgen <LODGenx64.exe>] <map folder>
"""
import argparse
import os
import subprocess
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--lodgen", help="draws houses and trees in the distance (comes with xEdit)")
    ap.add_argument("map")
    a = ap.parse_args()
    data = lambda name: os.path.join(a.data, name)
    site, out = os.path.join(a.map, "site"), os.path.join(a.map, "out")
    commands = [
            [os.path.join(TOOLS, "plain", "plain.py"), data("Fallout4.esm"), data("Fallout4 - Materials.ba2"),
             data("Fallout4 - Meshes.ba2"), site, "--textures", a.data, "--map", a.map],
            [os.path.join(TOOLS, "sites", "plugin.py"), data("Fallout4.esm"), site, out, "--template", a.template]]
    if a.lodgen:
        commands.append([os.path.join(TOOLS, "plain", "objectlod.py"), a.data, site, out, a.lodgen])
    for command in commands:
        code = subprocess.run([sys.executable, "-u"] + command).returncode
        if code:
            sys.exit(code)


if __name__ == "__main__":
    main()
