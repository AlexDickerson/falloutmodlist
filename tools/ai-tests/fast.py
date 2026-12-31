"""Plays a plan from scenarios.py several times faster than real time, on ordinary slots. See "Faster" in README.md.

python fast.py --as "<thread title>" --for "<what>" --plan <file or folder> --out <new folder> [--copies 2] [--wait 30] [--list changes.json]

Claims the slots, plays, checks that the copies really ran with the fixed step, and gives the slots back.
Exit code 0: every copy played its plan. 1: something went wrong. 2: not now, the slots are taken.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAP_MOD, CAP_FILE = "AI Tests - Frame Rate (dev only)", Path("F4SE/Plugins/HighFPSPhysicsFix.ini")
NO_CAP = {"InGameFPS": "0.0", "OutOfFocusFPS": "0.0", "FixPapyrusSpeed": "false"}
STARTED = re.compile(r"(?m)^suite\tevery frame counts as 1/60 s")


def without_cap(text):
    """The settings of High FPS Physics Fix with the frame cap off, and scripts that follow the frames."""
    for key, value in NO_CAP.items():
        text, found = re.subn(rf"(?m)^({key}\s*=\s*)[^\s;#]*", rf"\g<1>{value}", text)
        if found != 1:
            raise SystemExit(f"{key} is in the installed {CAP_FILE.name} {found} times instead of once")
    return text


def no_cap_mod(folder, installed):
    """A mod folder that takes the frame cap off. The file is another author's, so it is made from the installed one."""
    cap = folder / "no frame cap" / CAP_FILE
    cap.parent.mkdir(parents=True)
    cap.write_bytes(without_cap(installed.read_bytes().decode("utf-8")).encode("utf-8"))
    return folder / "no frame cap"


def merged(own, mods, graphics):
    """The caller's own changes to the list, with these mods on top of them. A setting that the caller changes too stays theirs."""
    ini = {file: {section: dict(values) for section, values in sections.items()} for file, sections in graphics.items()}
    for file, sections in own.get("ini", {}).items():
        for section, values in sections.items():
            ini.setdefault(file, {}).setdefault(section, {}).update(values)
    return {**own, "add": [*own.get("add", []), *map(str, mods)], "ini": ini}


def not_fast(out, copies):
    """The copies that didn't run with the fixed step."""
    traces = [out / f"copy-{n}" / "trace.tsv" for n in range(1, copies + 1)]
    return [t.parent.name for t in traces if not t.exists() or not STARTED.search(t.read_text(encoding="utf-8", errors="replace"))]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as", dest="who", required=True, help="the thread's title")
    ap.add_argument("--for", dest="what", required=True)
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--copies", type=int, default=2, help="AI tests of all threads together use at most three")
    ap.add_argument("--wait", type=float, default=30, help="minutes to wait for the slots")
    ap.add_argument("--within", type=float, help="the session is surely over within so many minutes, so it may use copies that are held for an install; it is ended then")
    ap.add_argument("--speed", type=int, default=0, help="at most this many times real time; 0: as fast as the PC can")
    ap.add_argument("--normal", action="store_true", help="real time, drawn, normal graphics, also without PrismaUI: to compare with")
    ap.add_argument("--list", dest="changes", help="your own changes to the mod list, such as an unfinished build; the same .json file as for game.py claim")
    ap.add_argument("--runner", type=Path, help="a mod folder with a newer AITestRunner than the installed one")
    ap.add_argument("--slots", required=True, type=Path, help="the folder with the shared config.json and state.json")
    ap.add_argument("--game", type=Path, help="default: game.py in the --slots folder")
    a = ap.parse_args()
    if not 1 <= a.copies <= 3:
        sys.exit("AI tests take one to three copies, so that other work has one (Alex)")
    a.plan, a.out, a.game = a.plan.resolve(), a.out.resolve(), a.game or a.slots / "game.py"
    if a.out.exists():
        sys.exit(f"{a.out} already exists; give each session its own folder")

    def game(*args):
        return subprocess.run([sys.executable, str(a.game), "--state", str(a.slots), *map(str, args)], capture_output=True, text=True)

    sys.path.insert(0, str(a.game.resolve().parent))       # for the modules next to it
    spec = importlib.util.spec_from_file_location("game", a.game)
    slot_tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(slot_tool)
    try:
        own = slot_tool.read_changes(a.changes) or {}
    except slot_tool.Trouble as error:
        sys.exit(str(error))
    mods = [a.runner.resolve()] if a.runner else []

    with tempfile.TemporaryDirectory(prefix="fast-") as temp:
        graphics, how = {}, ["--env", "IRONMAN_FIXED_STEP=0"]
        if not a.normal:
            base = Path(json.loads((a.slots / "config.json").read_text(encoding="utf-8"))["manager"]).parent
            mods.append(no_cap_mod(Path(temp), base / "mods" / CAP_MOD / CAP_FILE))
            graphics = json.loads((HERE / "fast.json").read_text(encoding="utf-8"))
            how = ["--draw-every", 0, "--env", "IRONMAN_FIXED_STEP=60", "--env", "IRONMAN_PATHS=1", "--env", f"IRONMAN_SPEED={a.speed}"]
        lists = Path(temp) / "changes.json"
        lists.write_text(json.dumps(merged(own, mods, graphics), indent=1), encoding="utf-8")
        claim = game("claim", "--as", a.who, "--for", a.what, "--slots", a.copies, "--minutes", 20, "--wait", a.wait, "--list", lists, "--no-ui", "--why-pc", "ai", *(["--within", a.within] if a.within else []))
        name = re.search(r"Claim (\w+):", claim.stdout)
        if not name:
            print((claim.stdout + claim.stderr).strip())
            sys.exit(claim.returncode or 1)
        print(claim.stdout.strip(), flush=True)
        try:
            run = game("run", name[1], "--plan", a.plan, "--out", a.out, *how)
            print((run.stdout + run.stderr).strip())
        finally:
            print(game("release", name[1]).stdout.strip())
    copies = min(a.copies, len(list(a.plan.glob("plan-*.txt")))) if a.plan.is_dir() else 1
    if not a.normal and (slow := not_fast(a.out, copies)):
        sys.exit(f"these ran in real time, or not at all: {', '.join(slow)}. The installed AITestRunner may be older than 0.5.2; see --runner")
    sys.exit(run.returncode)


if __name__ == "__main__":
    main()
