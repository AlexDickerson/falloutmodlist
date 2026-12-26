"""Memories: does loading the save from just before a scene undo everything the scene did? And what does the base game's
Castle fight need to run on its own?

python check.py --file extra/memories.py --no-ui ...

Nothing here needs a plugin. Set MEMORY_NOTES to a file to keep the raw answers of the Castle run."""
import contextlib
import json
import os
import time
from pathlib import Path

from checks import M4, ROOM, RIFLE_AMMO, Wrong, check
from session import CantTell

FALLOUT = "Fallout4.esm"
CASTLE_QUEST, CASTLE_PLACE = (FALLOUT, "03A457"), (FALLOUT, "0AE9A7")       # Min02 and DN133
FAT_MAN, CAPS, HOUR = (FALLOUT, "0BD56F"), (FALLOUT, "00000F"), (FALLOUT, "000038")
QUEEN_STAGES = 100, 170, 200, 260, 305      # the attack, the courtyard, the eggs, the Queen
STATS = "strength", "health", "experience", "rads"
leave = {"loaded": True}        # what the fault changes


@contextlib.contextmanager
def never_back(game, kit):
    """Leaves the memory without loading the save, and only then puts the player right."""
    leave["loaded"] = False
    try:
        yield
    finally:
        leave["loaded"] = True
        game.run(f"coc {ROOM}", "!wait 10")
        game.back()


def snapshot(game):
    """What a scene could leave behind in the player's game."""
    s = game.state()
    gun = s["gun"] or {}
    found = {f"stat {name}": round(game.number(f"player.getav {name}"), 1) for name in STATS}
    found |= {f"count of {name}": game.number(f"player.getitemcount {game.form(*item)}")
              for name, item in {"M4A1": M4, "rifle rounds": RIFLE_AMMO, "Fat Man": FAT_MAN, "caps": CAPS}.items()}
    found |= {"gun in hand": (gun.get("id"), gun.get("loaded"), sorted(gun.get("parts", [])))}
    found |= {f"stage of {name}": game.number(f"getstage {game.form(*quest)}") for name, quest in {"Min02": CASTLE_QUEST, "DN133": CASTLE_PLACE}.items()}
    return found


@check("memory-rollback", fault=never_back, last=True)
def rollback(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.settle()
    game.run(f"player.additem {game.form(*CAPS)} 123", "!wait 0.5")
    start = time.monotonic()
    game.reload()
    round_trip = time.monotonic() - start
    before = snapshot(game)

    game.run("player.removeallitems", "!wait 1", f"player.additem {game.form(*FAT_MAN)} 1", "player.modav strength 3",
             "player.modav experience 500", "player.modav rads 40", "player.damageav health 15", f"set {game.form(*HOUR)} to 3",
             f"startquest {game.form(*CASTLE_QUEST)}", f"setstage {game.form(*CASTLE_QUEST)} 100", "!wait 3", "coc TheCastleExt", "!wait 20")
    inside = snapshot(game)
    same = [name for name in before if inside[name] == before[name] and name != "stage of DN133"]
    if same:
        raise CantTell(f"the scene didn't change {', '.join(same)}, so there was nothing to undo: {json.dumps(inside)}")

    start = time.monotonic()
    if leave["loaded"]:
        game.back()
    load = time.monotonic() - start
    after = snapshot(game)
    # Health comes back by itself and rounds to the same number
    kept = [f"{name}: {before[name]} before, {after[name]} after" for name in before if after[name] != before[name]]
    if kept:
        raise Wrong(f"The scene left traces: {'; '.join(kept)}.")
    return f"All {len(before)} things are as they were before the scene. Saving and loading took {round_trip:.0f} s, going back {load:.0f} s."


@check("memory-castle", last=True)
def castle(game, kit):
    """Sets the vanilla quest's stages one by one on a character who never met the Minutemen, and notes who is there."""
    quest, notes = game.form(*CASTLE_QUEST), []

    def note(what, *commands):
        answers = game.run(*commands) if commands else []
        try:
            actors = game.actors()
        except (CantTell, ValueError) as error:
            actors = [{"name": str(error)}]
        notes.append({"at": what, "answers": answers, "stage": game.number(f"getstage {quest}"),
                      "place_stage": game.number(f"getstage {game.form(*CASTLE_PLACE)}"), "actors": actors, "state": game.state()})
        if file := os.environ.get("MEMORY_NOTES"):
            Path(file).write_text(json.dumps(notes, indent=1), encoding="utf-8")

    game.reload()
    try:
        game.run("tgm")
        note("at the Castle, no quest", "coc TheCastleExt", "!wait 20")
        note("quest started", f"startquest {quest}", "!wait 5", f"sqv {quest}")
        for stage in QUEEN_STAGES:
            note(f"stage {stage}", f"setstage {quest} {stage}", "!wait 15", f"sqv {quest}")
        note("30 seconds later", "!wait 30", f"sqv {quest}")
    finally:
        game.run("tgm")
        game.back()
    queen = [n["at"] for n in notes if any("queen" in (a.get("name") or "").lower() and not a.get("dead") for a in n["actors"])]
    if not queen:
        raise Wrong(f"The Queen never showed up. Stages reached: {[n['stage'] for n in notes]}.")
    return f"The Queen was there from \"{queen[0]}\" on. Stages reached: {[n['stage'] for n in notes]}."
