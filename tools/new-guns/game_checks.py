"""Game checks of IronManNewGuns.esp, for game-checks:

python check.py --file <this file> --list <a list with the two gun mods and the patch> ...

Set RIG_PICTURES to a folder to keep pictures of the bench."""
import json
import pathlib
import sys

from checks import Wrong, check, stat
from session import CantTell

HERE = pathlib.Path(__file__).resolve().parents[1] / "game-checks" / "extra"
sys.path.append(str(HERE))
import rig  # noqa: E402
import weapon_bench as wb  # noqa: E402

MUNITIONS = "Munitions - An Ammo Expansion.esl"
FIVE, FIVE_AMMO = ("FN57.esp", "000F9B"), (MUNITIONS, "000717")
AN, AN_AMMO = ("MWAN94.esp", "006304"), (MUNITIONS, "0007A2")
AK, AK_AMMO = ("Zenit.esp", "00032B"), (MUNITIONS, "0007A2")


def take(game, gun, ammo):
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    return game.hold(game.form(*gun), game.form(*ammo), 400)


def gun(game):
    return game.state()["gun"]


def said(game):
    log = game.log("SelectFire") or ""
    form = gun(game)["id"]
    return [line.split("is now in ")[1].strip() for line in log.splitlines() if f"weapon {form} is now in " in line]


def reloads(game, emptied_by):
    """One shot and a reload, then the whole magazine and a reload."""
    notes = []
    game.settle()
    full = gun(game)["capacity"]
    game.shots(0.1)
    game.settle()
    before = gun(game)["loaded"]
    game.run("!press ReadyWeapon", "!wait 7")
    notes.append(f"tactical reload {before} -> {gun(game)['loaded']} of {full}")
    for _ in range(emptied_by):
        if gun(game)["loaded"] == 0:
            break
        game.run("!press PrimaryAttack 3", "!wait 3.5")
    empty = gun(game)["loaded"]
    game.run("!wait 4")
    if gun(game)["loaded"] == 0:
        game.run("!press ReadyWeapon", "!wait 8")
    notes.append(f"empty reload {empty} -> {gun(game)['loaded']} of {full}")
    if gun(game)["loaded"] < full:
        raise Wrong("; ".join(notes))
    return notes


@check("newguns-five", fault=stat("actionpoints", 0))
def five(game, kit):
    held = take(game, FIVE, FIVE_AMMO)
    notes = [f"gun {json.dumps(held)}"]
    notes.append(f"item {game.run('!item FN57.esp 000F9B')[0].strip()}")
    game.settle()
    notes.append(f"trigger held 1.5 s fired {game.shots(1.5)}")
    for _ in range(3):
        game.settle()
        game.run("!press 78", "!wait 1")
    notes.append(f"modes said after N: {said(game)}")
    notes += reloads(game, 30)
    return " | ".join(notes)


@check("newguns-an", fault=stat("actionpoints", 0))
def an(game, kit):
    held = take(game, AN, AN_AMMO)
    notes = [f"gun {json.dumps(held)}", f"item {game.run('!item MWAN94.esp 006304')[0].strip()}"]
    seen = {}
    for _ in range(4):
        game.settle()
        game.run("!press 78", "!wait 1")
        mode = (said(game) or ["?"])[-1]
        if mode in seen:
            continue
        game.settle()
        tap = game.shots(0.1)
        game.settle()
        seen[mode] = tap, game.shots(1.0)
        if gun(game)["loaded"] < 15:
            game.run("!press ReadyWeapon", "!wait 7")
    notes.append(f"modes and rounds for a tap, held 1 s: {seen}")
    for _ in range(3):
        if (said(game) or [""])[-1] == "Full auto":
            break
        game.settle()
        game.run("!press 78", "!wait 1")
    try:
        notes += reloads(game, 8)
    except Wrong as wrong:
        raise Wrong(" | ".join(notes) + " | " + str(wrong))
    return " | ".join(notes)


@check("newguns-rate", fault=stat("actionpoints", 0))
def rate(game, kit):
    """Rounds in one second of full auto, beside the AK-74M's."""
    found = []
    for name, weapon, ammo in (("AN-94", AN, AN_AMMO), ("AK-74M", AK, AK_AMMO)):
        held = take(game, weapon, ammo)
        for _ in range(3):
            if (said(game) or ["Full auto"])[-1] == "Full auto":
                break
            game.settle()
            game.run("!press 78", "!wait 1")
        game.settle()
        found.append(f"{name}: {game.shots(1.0)} rounds in 1 s, mode {(said(game) or ['as built'])[-1]}, damage {held.get('damage')}, gun {json.dumps(held)}")
    return " | ".join(found)


@check("newguns-bench", fault=stat("actionpoints", 0))
def bench(game, kit):
    found = []
    for name, weapon, ammo in (("five", FIVE, FIVE_AMMO), ("an94", AN, AN_AMMO)):
        take(game, weapon, ammo)
        game.settle()
        game.run("!press ReadyWeapon 1.5", "!wait 3")     # put away
        game.view("First")
        before = game.state()
        try:
            opened = wb.bench(game)
            opened.__enter__()
        except CantTell as why:
            raise CantTell(f"{why}; drawn {before['drawn']}, menus {game.state()['menus']}, place {game.state()['place']}, "
                           f"bench said {(game.log('FieldInventory') or '')[-300:]!r}")
        try:
            rows = wb.page(game)
            for slot in range(len(rows["slots"])):
                now = wb.page(game)
                if now["slot"] != slot:
                    wb.step(game, now["slot"], slot)
                    now = wb.page(game)
                found.append(f"{name} [{now['slots'][slot]['name']}]: " + ", ".join(m["name"] for m in now["mods"]))
                rig.picture(game, f"{name}-bench-{slot:02d}")
        finally:
            opened.__exit__(None, None, None)
    return " | ".join(found)
