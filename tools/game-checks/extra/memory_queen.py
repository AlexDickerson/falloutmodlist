"""Memories: what wakes the Castle's Mirelurk Queen for a character who never met the Minutemen, and does she fight?

python check.py --no-ui --file extra/memory_queen.py --only memory-queen ...

First the quest's own way (Min02 to the eggs, then DN133 400 and, if the reveal scene doesn't get there by itself, Min02 301),
then on a freshly loaded save the shortest way (DN133 401 alone). The player can be hurt but can't die (tim).
Set MEMORY_NOTES to a file to keep what was seen every few seconds."""
import json
import os
import time
from pathlib import Path

from checks import Wrong, check
from session import CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

QUEEN = "001184F1"
MIN02, DN133 = ("Fallout4.esm", "03A457"), ("Fallout4.esm", "0AE9A7")
NEAR = 700          # game units: close enough to hit with her claws or be beside the player


def number(game, command):
    try:
        return game.number(command)
    except CantTell:
        return None


def sample(game, since):
    state = game.state()
    queen = next((a for a in game.actors() if a["id"] == QUEEN), None)
    return {"after": round(time.monotonic() - since), "player health": state.get("health"), "player": [round(v) for v in state["place"]],
            "queen": queen and {k: queen.get(k) for k in ("distance", "health", "combat", "dead", "loaded")},
            "queen at": [number(game, f"{QUEEN}.getpos {axis}") for axis in "xyz"],
            "Min02": number(game, f"getstage {game.form(*MIN02)}"), "DN133": number(game, f"getstage {game.form(*DN133)}"),
            "301 done": number(game, f"getstagedone {game.form(*MIN02)} 301"), "401 done": number(game, f"getstagedone {game.form(*DN133)} 401")}


def watch(game, seconds, keep):
    since, seen = time.monotonic(), []
    while time.monotonic() - since < seconds:
        game.run("!wait 4")
        seen.append(sample(game, since))
        keep(seen)
    return seen


def verdict(seen):
    queens = [s["queen"] for s in seen if s["queen"]]
    return {"fought": any(q["combat"] for q in queens),
            "came near": any(q["distance"] <= NEAR for q in queens),
            "nearest": min((q["distance"] for q in queens), default=None),
            "player lowest health": min((s["player health"] for s in seen), default=None)}


@check("memory-queen", last=True)
def queen(game, kit):
    notes = {}

    def save_notes():
        if file := os.environ.get("MEMORY_NOTES"):
            Path(file).write_text(json.dumps(notes, indent=1), encoding="utf-8")

    def stage(name, part, seconds=120):
        def keep(seen):
            notes[name][part] = seen
            save_notes()
        notes[name][part] = []
        return watch(game, seconds, keep)

    game.reload()
    quest, place = game.form(*MIN02), game.form(*DN133)
    for name in ("quest way", "short way"):
        notes[name] = {}
        notes[name]["tim"] = game.run("tim")[0]
        try:
            game.run("coc TheCastleExt", "!wait 20")
            notes[name]["arrival"] = sample(game, time.monotonic())
            if name == "quest way":
                game.run(f"startquest {quest}", "!wait 5")
                # 50 is where the player accepts: it brings in the Minutemen, and DN133 only passes things on to Min02 once it is set
                for s in (50, 100, 170, 200, 260):
                    game.run(f"setstage {quest} {s}", "!wait 8")
                notes[name]["before the reveal"] = sample(game, time.monotonic())
                game.run(f"setstage {place} 400")
                seen = stage(name, "after DN133 400", 40)
                if not any(s["301 done"] for s in seen):
                    game.run(f"setstage {quest} 301")
                    notes[name]["301 had to be set by hand"] = True
                seen += stage(name, "watched", 80)
            else:
                game.run(f"setstage {place} 401")
                seen = stage(name, "watched", 90)
            if not verdict(seen)["came near"]:       # she didn't come to the player, so the player goes to her
                game.run(f"player.moveto {QUEEN} 900 0 200", "!wait 3")
                seen += stage(name, "beside her", 45)
            notes[name]["verdict"] = verdict(seen)
            save_notes()
        finally:
            game.run("tim")
            game.back()
    told = {name: notes[name].get("verdict") for name in notes}
    if not any(v and v["fought"] for v in told.values()):
        raise Wrong(f"The Queen never fought: {told}")
    return f"Quest way: {told['quest way']}. Short way: {told['short way']}."
