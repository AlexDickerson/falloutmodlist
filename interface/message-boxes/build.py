"""Compiles the screens to mod/Interface. See README.md for what it needs.

python build.py --royale <folder with the compiler's jars> --playerglobal <playerglobal.swc> [--tests <folder>]
"""
import argparse
import os
import subprocess
from pathlib import Path

import swf

HERE = Path(__file__).resolve().parent
FONTS = [f"IronMan={HERE / 'fonts/MPLUS1Code-Regular.ttf'}", f"IronManBold={HERE / 'fonts/MPLUS1Code-Bold.ttf'}"]


def compile(source, out, a):
    out.mkdir(parents=True, exist_ok=True)
    file = out / f"{source.stem}.swf"
    subprocess.run(["java", "-cp", os.path.join(a.royale, "*"), "org.apache.royale.compiler.clients.MXMLC", f"-external-library-path+={a.playerglobal}",
                    "-target-player=11.2", "-swf-version=15", "-static-link-runtime-shared-libraries=true", "-debug=false", "-default-size", "1280", "720",
                    "-default-frame-rate=30", f"-source-path={HERE / 'src'}", "-output", str(file), str(source)], check=True)
    swf.main(file, *FONTS)
    print(file, file.stat().st_size, "bytes")
    return file


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--royale", required=True)
    ap.add_argument("--playerglobal", required=True)
    ap.add_argument("--tests", help="also compile the test's stand-in for the game, to this folder")
    a = ap.parse_args()
    for name in ("MessageBoxMenu", "SleepWaitMenu"):
        compile(HERE / "src" / f"{name}.as", HERE / "mod" / "Interface", a)
    if a.tests:
        for name in ("BoxHarness", "RestHarness"):
            compile(HERE / "tests" / f"{name}.as", Path(a.tests), a)
        compile(HERE / "tests" / "BoxLog.as", Path(a.tests) / "log" / "Interface", a).replace(Path(a.tests) / "log" / "Interface" / "MessageBoxMenu.swf")
