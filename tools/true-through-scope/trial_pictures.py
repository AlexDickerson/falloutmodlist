"""Takes pictures of the trial scopes in one test copy that runs its own mod list. For the PC.

    python -B trial_pictures.py --slots-code <folder of game.py with own lists> --checks <tools/game-checks> --slots <_slots\\game>
        --changes changes.json --series pictures.json --as "<thread title>" --out <new folder>

The copy is closed afterwards and never handed to the picture queue, because its mod list is not the installed one.
"""
import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    for name in ("slots-code", "checks", "slots", "changes", "series", "as", "out"):
        ap.add_argument("--" + name, required=True, dest=name.replace("-", "_") if name != "as" else "who")
    ap.add_argument("--wait", type=float, default=60)
    a = ap.parse_args()
    sys.path[:0] = [a.slots_code, a.checks]
    import game
    import picture_queue
    import pictures
    picture_queue.hand_over = lambda *_, **__: False
    slots = game.Slots(a.slots, json.loads((Path(a.slots) / "config.json").read_text(encoding="utf-8")))
    slots.changes = game.read_changes(a.changes, ())
    missing = pictures.play(slots, json.loads(Path(a.series).read_text(encoding="utf-8")), Path(a.out), a.who, a.wait)
    print("Missing: " + ", ".join(missing) if missing else "All pictures are there.")
    return 3 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
