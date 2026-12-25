"""Checks a round of the mod list in the real game, before Alex plays it. See README.md.

python check.py --round round.json --out results\\name             every check
python check.py --out results\\name --only util-load,health-500    some of them
python check.py --round round.json --out results\\name --prove     and whether each one notices a fault

Exit code 0: everything passed. 1: a check failed, or couldn't measure. 2: not now, someone else has the PC.
"""
import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "game-slots"))
from checks import CHECKS, ROOM, Wrong          # noqa: E402
from game import NotNow, Slots, Trouble         # noqa: E402
from session import CantTell, Game              # noqa: E402


def read_kit(round):
    """The items of the round's test kit. Two checks that want the same one share it, and the larger count wins."""
    kit = {}
    for section in round.get("sections", []):
        for owner in [section, *section.get("items", [])]:
            for entry in owner.get("kit", []):
                key = entry["plugin"].lower(), int(entry["id"], 16)
                if key not in kit or kit[key].get("count", 1) < entry.get("count", 1):
                    kit[key] = {"label": f"{entry['plugin']} {entry['id']}", **entry}
    return list(kit.values())


def attempt(check, game, kit):
    """(state, note): passed, partly, failed, or unknown if the check itself didn't work."""
    try:
        if check.controls:
            game.ready()
        note = check.run(game, kit)
        return ("partly" if check.left else "passed"), note
    except Wrong as error:
        return "failed", str(error)
    except (CantTell, ValueError, KeyError, IndexError, TypeError) as error:
        return "unknown", f"{type(error).__name__}: {error}" if not isinstance(error, CantTell) else str(error)


def play(slots, chosen, kit, out, prove, say=print, clock=time.time):
    """Runs the checks in one copy of the game and returns {id: result}."""
    results, began = {}, clock()
    installed = slots.installed()
    claim, _ = slots.claim("Automate the test checklist", "checking the installed round", minutes=30)
    try:
        if problems := slots.start(claim, ROOM):
            note = f"The game didn't get to the test room: {'; '.join(problems)}."
            say(note)
            results["util-load"] = {"state": "failed", "note": note}
        else:
            game, loaded = Game(slots, claim, began), False
            for check in sorted(chosen, key=lambda c: not c.fresh):
                slots.renew(claim, 20)
                if not check.fresh and not loaded:
                    # The way the tests start a game doesn't tell plugins about a new game, and some wait for that. Loading does.
                    loaded = True
                    try:
                        game.reload()
                    except (CantTell, ValueError, KeyError, OSError) as error:
                        say(f"no save was loaded, so some plugins may not be at work: {error}")
                state, note = attempt(check, game, kit)
                result = {"state": state, "note": note} | ({"left": check.left} if state == "partly" else {})
                if prove and state in ("passed", "partly"):
                    with check.fault(game, kit):
                        found, why = attempt(check, game, kit)
                    result |= {"notices_fault": found == "failed", "with_fault": why}
                say(f"{state:8} {check.id}: {note}" + (f"\n         with a fault: {found}, {why}" if "with_fault" in result else ""))
                results[check.id] = result
    except Trouble as error:        # the game closed or stopped answering, so the rest can't run
        text = traceback.format_exc(limit=2)
        say(f"stopped: {error}\n{text}")
        results["util-load"] = {"state": "failed", "note": f"The game stopped during the checks: {error}."}
    finally:
        try:
            slots.stop(claim, out)
        finally:
            slots.release(claim)
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"at": at, "build": installed["version"], "minutes": round((clock() - began) / 60, 1),
            "results": {k: {**r, "at": at, "build": installed["version"]} for k, r in results.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slots", required=True, help="the game-slots folder with config.json and the shared state")
    ap.add_argument("--round", help="the round's file, for its test kit")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", help="names of checks, with commas")
    ap.add_argument("--prove", action="store_true", help="also break each thing on purpose, to see whether its check notices")
    a = ap.parse_args(argv)
    names = a.only.split(",") if a.only else [c.id for c in CHECKS]
    if unknown := set(names) - {c.id for c in CHECKS}:
        ap.error(f"no check called {', '.join(sorted(unknown))}")
    out = Path(a.out)
    if out.exists():
        ap.error(f"{out} already exists; give each session its own folder")
    kit = read_kit(json.loads(Path(a.round).read_text(encoding="utf-8"))) if a.round else []
    slots = Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
    report = play(slots, [c for c in CHECKS if c.id in names], kit, out, a.prove)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    results = report["results"].values()
    count = {s: sum(r["state"] == s for r in results) for s in ("passed", "partly", "failed", "unknown")}
    print(f"Build {report['build']}, {report['minutes']} minutes: " + ", ".join(f"{n} {s}" for s, n in count.items()))
    return 1 if count["failed"] or count["unknown"] or any(r.get("notices_fault") is False for r in results) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except NotNow as error:
        print(f"Not now: {error}", file=sys.stderr)
        sys.exit(2)
