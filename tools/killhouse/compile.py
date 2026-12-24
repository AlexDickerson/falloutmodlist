"""Compile scripts/*.psc to scripts/*.pex. Needs mono and the Creation Kit's files.

python compile.py --compiler "<Papyrus Compiler folder>" --base "<Data/Scripts/Source/Base>"
"""
import argparse
import glob
import os
import subprocess
import tempfile

import pasm

ap = argparse.ArgumentParser()
ap.add_argument("--compiler", required=True)
ap.add_argument("--base", required=True)
a = ap.parse_args()
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts")
with tempfile.TemporaryDirectory() as out:
    for path in sorted(glob.glob(os.path.join(here, "*.psc"))):
        name = os.path.basename(path)[:-4]
        # -op writes the assembly text and stops there; the assembler itself doesn't run under mono.
        r = subprocess.run(["mono", os.path.join(a.compiler, "PapyrusCompiler.exe"), name + ".psc", f"-i={here};{os.path.abspath(a.base)}",
                            f"-o={out}", f"-f={os.path.join(os.path.abspath(a.base), 'Institute_Papyrus_Flags.flg')}", "-op"],
                           capture_output=True, text=True)
        made = os.path.join(out, name + ".pas")
        if not os.path.exists(made):
            raise SystemExit(r.stdout + r.stderr)
        with open(made, encoding="latin1") as f:
            blob = pasm.assemble(f.read())
        with open(path[:-4] + ".pex", "wb") as f:
            f.write(blob)
        print(name + ".pex", len(blob), "bytes")
