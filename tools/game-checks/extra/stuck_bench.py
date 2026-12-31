"""Engine Fixes 0.16.0: a workbench's menu that the game never destroys is cleaned up, and a save that holds its lock is freed.

python check.py --file extra/stuck_bench.py --list <the new EngineFixes, see below> --no-ui ...

The fault is rare (1 of 37 visits), so [Debug] iLeakBench in the list's MCM\\Config\\EngineFixes\\settings.ini causes it:
- 0: stuck-bench-normal. Leaving works as before.
- 1: stuck-bench-cleaned and stuck-bench-save. The fault, then the fix.
- 2: stuck-bench-control. The fault without the fix, which shows that the player really is stuck then."""
import math
import re
import time

from checks import Wrong, check
from session import MENUS, CantTell

# The armor bench of the room, whose menu (ExamineMenu) is the weapon bench's too: that one doesn't open on a server copy. Then those of the test range (gear_range.py): x, y and the way its user looks
BENCHES = {"armor workbench": ("Fallout4.esm", "1A0B77", -888, -240, 270), "chemistry station": ("GearTest.esp", "000B6C", -1180, -270, 270),
           "cooking stove": ("GearTest.esp", "000BB1", -1160, -130, 270), "robot workbench": ("GearTest.esp", "000BB3", -1050, 780, 0)}
LEFTOVER, CLEANED = "closed but was never destroyed", "is cleaned up"


def said(game):
    return game.log("EngineFixes") or ""


def mode(game, wanted):
    found = re.search(r"iLeakBench=(\d)", said(game))
    if (has := int(found[1]) if found else 0) != wanted:
        raise CantTell(f"this check needs iLeakBench={wanted}, and the game has {has}")
    if "on: leaving a workbench never leaves the player stuck" not in said(game):
        raise Wrong("The fix isn't on.")


def open_menus(game):
    return set(game.state()["menus"]) - MENUS


def visit(game, name, after=("!wait 4",)):
    """Opens the bench and closes its menu, with `after` in the same batch. Returns the menu's name."""
    plugin, number, x, y, turn = BENCHES[name]
    for away in (110, 80, 140):
        game.run(f"player.setpos x {x - away * math.sin(math.radians(turn)):.0f}", f"player.setpos y {y - away * math.cos(math.radians(turn)):.0f}",
                 f"player.setangle z {turn}", "player.setangle x 25", "!wait 1", f"{game.form(plugin, number)}.activate player")
        for _ in range(8):
            game.run("!wait 1")
            if menus := open_menus(game):
                game.run("!wait 1", *(f'cgf "UI.CloseMenu" "{m}"' for m in sorted(menus)), *after)
                return ", ".join(sorted(menus))
    raise CantTell(f"the {name} didn't open")


def step(game):
    """How far one second of walking back gets the player."""
    start = game.state()["place"]
    game.run("!press Back 1", "!wait 0.4")
    return round(math.dist(start[:2], game.state()["place"][:2]))


def pipboy(game):
    game.run("!press Pipboy", "!wait 3")
    opened = "PipboyMenu" in game.state()["menus"]
    if opened:
        game.run('cgf "UI.CloseMenu" "PipboyMenu"', "!wait 3")
    return opened


def threads(game):
    """The cleanup has to run where the game destroys these menus itself: on the thread of its main loop."""
    if own := re.search(r"the game destroyed \w+ on thread (\d+), and its main loop is thread (\d+)", said(game)):
        if own[1] != own[2]:
            raise Wrong(f"The game destroys the menu on thread {own[1]}, but its main loop is thread {own[2]}.")
    if len(ours := set(re.findall(r"Cleaning it up on thread (\d+)", said(game)))) > 1:
        raise Wrong(f"The cleanup ran on several threads: {sorted(ours)}")
    return own[0] if own else f"All on thread {', '.join(ours)}"


def visits(game, leaked):
    steps = {}
    for name in BENCHES:
        game.ready()
        before = said(game)
        menu = visit(game, name)
        new = said(game)[len(before):]
        expected = leaked and "MessageBoxMenu" not in menu      # the robot workbench has no robot here and only says so
        if (LEFTOVER in new, CLEANED in new) != (expected, expected):
            raise Wrong(f"After the {name} ({menu}) the log says: {new.strip() or 'nothing'}")
        steps[f"{name} ({menu})"] = step(game)
    if stuck := [name for name, moved in steps.items() if moved < 20]:
        raise Wrong(f"The player can't move after the {' and the '.join(stuck)}. Steps: {steps}")
    return f"The player walks after each. Steps: {steps}."


@check("stuck-bench-normal")
def normal(game, kit):
    mode(game, 0)
    return "No menu was left over. " + visits(game, False) + " " + threads(game)


@check("stuck-bench-cleaned")
def cleaned(game, kit):
    mode(game, 1)
    return "Each menu was left over on purpose and cleaned up. " + visits(game, True) + " " + threads(game) + ". " + " | ".join(
        line.split("] ")[-1] for line in said(game).splitlines() if LEFTOVER in line)


@check("stuck-bench-save")
def save(game, kit):
    mode(game, 1)
    game.ready()
    name = f"StuckBench{game.slots.slot(game.claim, game.copy)}"
    visit(game, "armor workbench", ("!wait 0.3", f"save {name}", "!wait 5"))      # saved before the cleanup, 1.5 s after closing
    before = len(said(game))
    game.run(f"load {name}")
    for _ in range(30):
        time.sleep(2)
        if "the layer is now" in said(game)[before:]:
            break
    new = said(game)[before:]
    if "the save holds a workbench's lock" not in new:
        raise CantTell(f"the save didn't hold the lock, so there was nothing to lift. Log: {new.strip() or 'nothing'}")
    if "the layer is now FFFFFFFF, FFFFFFFF" not in new:
        raise Wrong(f"The lock is still there after the load: {new.strip()}")
    game.run("!wait 3")
    moved, opened = step(game), pipboy(game)
    if moved < 20 or not opened:
        raise Wrong(f"After loading, a step is {moved} units and the Pip-Boy {'opens' if opened else 'stays shut'}.")
    return f"The lock in the save was lifted: a step is {moved} units and the Pip-Boy opens."


@check("stuck-bench-control")
def control(game, kit):
    mode(game, 2)
    game.ready()
    free = step(game), pipboy(game)
    if free[0] < 20 or not free[1]:
        raise CantTell(f"already before the bench a step is {free[0]} units and the Pip-Boy {'opens' if free[1] else 'stays shut'}")
    visit(game, "armor workbench")
    stuck = step(game), pipboy(game)
    if stuck[0] >= 20 or stuck[1]:
        raise Wrong(f"The fault doesn't show: a step is {stuck[0]} units and the Pip-Boy {'opens' if stuck[1] else 'stays shut'}.")
    return f"Without the fix the player is stuck: a step went from {free[0]} to {stuck[0]} units, and the Pip-Boy stays shut."
