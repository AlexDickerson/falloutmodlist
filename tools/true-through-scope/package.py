"""Puts the scope plugin, our lens, reticles and settings together as one mod folder for a test copy's own list.

    python -B package.py --plugin <unpacked true-through-scope build> --models <models.zip> [...] --list trials.json --out <mod folder>
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugin", required=True)
    ap.add_argument("--models", nargs="+", default=[])
    ap.add_argument("--list")
    ap.add_argument("--places", help="scopes.json, instead of --models and --list")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if os.path.exists(a.out):
        raise SystemExit(a.out + " exists already")
    shutil.copytree(a.plugin, a.out)
    shape = os.path.join(a.out, "Meshes", "TTS", "ScopeShape")
    os.makedirs(shape)

    def run(script, *args):
        subprocess.run([sys.executable, "-B", os.path.join(HERE, script), *args], check=True)
    run("lens_model.py", os.path.join(shape, "IronManLens.nif"))
    run("reticle.py", os.path.join(a.out, "Textures", "TTS", "Reticle"))
    run("settings.py", *(["--places", a.places] if a.places else ["--models", *a.models, "--list", a.list]), "--out",
        os.path.join(a.out, "F4SE", "Plugins", "TrueThroughScope", "WeaponConfigs"))


if __name__ == "__main__":
    main()
