"""The round trip of the Memories plugin: save, play a prepared save, come back, get the reward once.

python check.py --file extra/memory_trip.py --list changes.json --no-ui --prove ...

changes.json adds the folder IronManMemories from the build. The memory is a plain save made in this session."""
import contextlib
import itertools
import re
import shutil
import sys
import time
from pathlib import Path

from checks import M4, RIFLE_AMMO, Wrong, check
from session import CantTell

sys.path.insert(0, str(Path(__file__).parent))
from memory_look import CAPS, FAT_MAN, snapshot  # noqa: E402

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

MEMORY, SCENE, RETURN, REWARD = "testroom", "MemoryScene", "MemoryReturn", 100
broken = {"reward": REWARD}
runs = itertools.count(1)


@contextlib.contextmanager
def wrong_reward(game, kit):
    broken["reward"] = REWARD - 1
    try:
        yield
    finally:
        broken["reward"] = REWARD


def folder(game):
    path = game.slots.copy(game.slots.slot(game.claim, game.copy)) / "IronManMemories"
    if not path.is_dir():
        raise CantTell(f"the plugin made no folder at {path}, its log: {game.log('IronManMemories')}")
    return path


def caps(game):
    return game.number(f"player.getitemcount {game.form(*CAPS)}")


def files(game, start=""):
    return {f.name: f.stat().st_mtime_ns for f in game.saves().glob(f"{start}*.fos")}


def call(game, function, *args):
    game.run(f'cgf "IronManMemories.{function}"' + "".join(f' "{a}"' for a in args))


def until(game, there, what, seconds=120):
    """Waits for a load to end. The game refuses commands meanwhile."""
    start, last = time.monotonic(), None
    while time.monotonic() - start < seconds:
        game.slots.sleep(1)
        with contextlib.suppress(CantTell, ValueError):
            s = last = game.state()
            if "LoadingMenu" not in s["menus"] and not s["paused"] and there(s):
                game.run("!wait 3")
                return round(time.monotonic() - start)
    seen = last and {k: last.get(k) for k in ("gun", "paused", "menus", "place")}
    with contextlib.suppress(CantTell, ValueError):
        seen = {**(seen or {}), "Fat Man": game.number(f"player.getitemcount {game.form(*FAT_MAN)}")}
    raise Wrong(f"{what} didn't happen within {seconds} s. The game then: {seen}. Log: {(game.log('IronManMemories') or 'none')[-1500:]}")


def enter(game):
    call(game, "Enter", MEMORY)
    fat_man, rifle = game.form(*FAT_MAN), game.form(*M4)
    return until(game, lambda s: game.number(f"player.getitemcount {fat_man}") == 1 and not game.number(f"player.getitemcount {rifle}"),
                 "Entering the memory")


def home(game, function="Finish"):
    rifle = game.form(*M4)
    if function:
        call(game, function)
    return until(game, lambda s: game.number(f"player.getitemcount {rifle}") == 1, "Coming back")


def prepare(game):
    """The memory: no gear but a Fat Man in the bag, another strength. Then the player's own game, with a rifle in hand."""
    global MEMORY
    MEMORY = f"testroom{next(runs)}"    # a memory rewards once per game, so each run of a check needs one of its own
    target = folder(game) / "prepared"
    target.mkdir(exist_ok=True)
    call(game, "Leave")     # a check that failed in this game can have left a memory open. Without one this does nothing
    game.slots.sleep(10)
    until(game, lambda s: True, "Leaving an open memory")
    # A gun that is taken away while in hand stays there, empty, and would be saved into the memory
    game.run(f"player.unequipitem {game.form(*M4)}", "!wait 2", "player.removeallitems", "!wait 1", f"player.additem {game.form(*FAT_MAN)} 1", "player.modav strength 3", "!wait 1",
             f"save {MEMORY}", "!wait 6", "player.modav strength -3")
    for end in (".fos", ".f4se"):
        made = game.saves() / f"{MEMORY}{end}"
        if not made.exists():
            raise CantTell(f"the game wrote no {made}")
        shutil.copyfile(made, target / made.name)
        made.unlink()
    (target / f"{MEMORY}.ini").write_text(f"[Reward]\nsItem=Fallout4.esm|00000F\niCount={REWARD}\n")
    game.run("player.removeallitems", "!wait 1")
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.settle()
    game.run(f"player.additem {game.form(*CAPS)} 23", "!wait 0.5")
    game.reload()


def same(before, after, more=0):
    after = after | {"count of caps": after["count of caps"] - more}
    if wrong := [f"{n}: {before[n]} before, {after[n]} after" for n in before if before[n] != after[n]]:
        raise Wrong(f"The player's game isn't as before: {'; '.join(wrong)}. (Reward of {more:g} caps taken off.)")


@check("memory-trip", fault=wrong_reward, last=True, group="memory")
def trip(game, kit):
    prepare(game)
    before = snapshot(game)
    there = enter(game)
    inside = snapshot(game)
    if inside["stat strength"] != before["stat strength"] + 3 or inside["count of M4A1"]:
        raise Wrong(f"The memory has the wrong character: {inside}")
    saved = files(game)
    game.run('cgf "Game.RequestAutoSave"', "!wait 5", "!press 116", "!wait 5")
    if files(game) != saved:
        raise Wrong(f"The game could be saved inside the memory: {set(files(game).items()) - set(saved.items())}")
    back = home(game)
    game.run("!wait 5")
    same(before, snapshot(game), broken["reward"])
    if files(game, SCENE):
        raise Wrong("The memory's save is still in the saves folder.")

    enter(game)
    home(game)
    game.run("!wait 5")
    same(before, snapshot(game), broken["reward"])
    return f"In {there} s into the memory and {back} s back, as before but for {REWARD} caps. No saving inside, and no second reward."


@check("memory-ways-out", last=True, group="memory")
def ways_out(game, kit):
    """Everything but finishing: no reward, and the player's game is as before."""
    prepare(game)
    before = snapshot(game)
    enter(game)
    home(game, "Leave")
    game.run("!wait 5")
    same(before, snapshot(game))

    enter(game)     # what the game does after a death: it loads the newest save
    newest = max(files(game, RETURN).items(), key=lambda f: f[1])[0][:-4]
    game.run(f"load {newest}")
    home(game, None)
    game.run("!wait 5")
    same(before, snapshot(game))

    enter(game)     # another game, loaded by hand
    game.run(f"load GameCheck{game.slots.slot(game.claim, game.copy)}")
    home(game, None)
    game.run("!wait 5")
    same(before, snapshot(game))
    game.run("save AfterMemory", "!wait 6")
    if "AfterMemory.fos" not in files(game):
        raise Wrong("After a memory, the game can't be saved any more.")
    saved = files(game)
    game.run('cgf "Game.RequestAutoSave"', "!wait 6")
    blocked = "" if files(game) != saved else " An autosave wrote no file, so whether those work again is open."
    return f"Leaving, dying and loading another game all lead back without a reward or a trace.{blocked}"


@check("memory-misfit", last=True, group="memory")
def misfit(game, kit):
    """A memory made with a plugin that this list lacks is refused."""
    prepared = folder(game) / "prepared"
    raw = (prepared / f"{MEMORY}.fos").read_bytes()
    found = re.search(rb"(?i)mwiim4\.esp", raw)     # the save spells it as the file is named, here MWIIM4.esp
    if not found:
        raise CantTell("the plugin's name isn't in the save as plain text")
    (prepared / "misfit.fos").write_bytes(raw[:found.end() - 3] + b"xxx" + raw[found.end():])
    shutil.copyfile(prepared / f"{MEMORY}.f4se", prepared / "misfit.f4se")
    saved, place = files(game, RETURN), game.state()["place"]
    call(game, "Enter", "misfit")
    game.run("!wait 10")
    log = game.log("IronManMemories") or ""
    if "missing: mwiim4.xxx" not in log.lower() or files(game, RETURN) != saved or game.state()["place"] != place:
        raise Wrong(f"The memory wasn't refused. Log: {log[-800:]}")
    return "A memory made with a plugin that isn't loaded is refused before anything is saved."
