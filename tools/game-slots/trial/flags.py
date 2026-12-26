"""What each flag of the usvfs link call does, measured on small folders of its own: python flags.py <usvfs_x64.dll> <new folder>"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from own_list import FileSystem  # noqa: E402

PROBE = r"""@echo off
if exist "%~1\top.txt" echo top
if exist "%~1\deep\below.txt" echo deep
echo x> "%~1\new.txt"
if exist "%~1\new.txt" echo new
"""


def one(dll, folder, flags):
    source, target = folder / "source", folder / "target"
    (source / "deep").mkdir(parents=True)
    target.mkdir()
    (source / "top.txt").write_text("x")
    (source / "deep" / "below.txt").write_text("x")
    (folder / "probe.cmd").write_text(PROBE, newline="\r\n")
    system = FileSystem(dll, f"ironman_flags_{flags}")
    print("LINK", system.dll.usvfsVirtualLinkDirectoryStatic(str(source), str(target), flags), flush=True)
    system.start(["cmd.exe", "/c", "call", str(folder / "probe.cmd"), str(target)], folder)
    time.sleep(3)


def measured(dll, folder):
    found = {}
    for flags in (0, 1, 2, 4, 8, 12, 16):
        here = folder / f"flags-{flags}"
        out = subprocess.run([sys.executable, __file__, str(dll), str(here), str(flags)], capture_output=True, text=True, timeout=60)
        seen = [w for w in ("top", "deep", "new") if w in out.stdout.split()]
        place = "source" if (here / "source/new.txt").exists() else "target" if (here / "target/new.txt").exists() else "nowhere"
        found[flags] = (seen, place)
        print(flags, seen, "new file in", place, out.stderr[-300:] if out.returncode else "")
    return found


if __name__ == "__main__":
    if len(sys.argv) == 4:
        one(sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]))
    else:
        found = measured(sys.argv[1], Path(sys.argv[2]))
        both, recursive, create = FileSystem.RECURSIVE | FileSystem.CREATE_TARGET, FileSystem.RECURSIVE, FileSystem.CREATE_TARGET
        good = "deep" in found[recursive][0] and found[recursive][1] == "target" and "deep" not in found[create][0] and \
            found[create][1] == "source" and "deep" in found[both][0] and found[both][1] == "source"
        print("FLAGS AS EXPECTED" if good else "FLAGS NOT AS EXPECTED")
        sys.exit(not good)
