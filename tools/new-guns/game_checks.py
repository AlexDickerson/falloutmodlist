"""Game checks of IronManNewGuns.esp, for game-checks:

python check.py --file <this file> --list <a list with the two gun mods and the patch> ...

Set RIG_PICTURES to a folder to keep pictures of the bench."""
import json
import pathlib
import sys

from checks import M4, RIFLE_AMMO, Wrong, check, stat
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
    """The bench with an installed gun first, then with each new one, all the same way."""
    found = []
    for name, weapon, ammo in (("m4", M4, RIFLE_AMMO), ("five", FIVE, FIVE_AMMO), ("an94", AN, AN_AMMO)):
        take(game, weapon, ammo)
        try:
            with wb.bench(game):
                rows = wb.page(game)
                for slot in range(len(rows["slots"])):
                    now = wb.page(game)
                    if now["slot"] != slot:
                        wb.step(game, now["slot"], slot)
                        now = wb.page(game)
                    found.append(f"{name} [{now['slots'][slot]['name']}]: " + ", ".join(m["name"] for m in now["mods"]))
                    rig.picture(game, f"{name}-bench-{slot:02d}")
                    if name == "m4":
                        break
        except (CantTell, Wrong) as why:
            found.append(f"{name}: DID NOT WORK: {why}; menus {game.state()['menus']}")
    return " | ".join(found)


@check("newguns-pictures", fault=stat("actionpoints", 0))
def pictures_of_guns(game, kit):
    """Each gun of PICTURE_SERIES from the hip and down the sights, at noon under a clear sky. Saved as RIG_PICTURES does."""
    import os
    from parts_and_reloads import fit
    from session import OPEN
    done = []
    for entry in json.loads(pathlib.Path(os.environ["PICTURE_SERIES"]).read_text(encoding="utf-8")):
        name = entry["item"]
        game.ready(OPEN)
        held = take(game, entry["gun"], AN_AMMO if entry["gun"][0] == AN[0] else FIVE_AMMO)
        form = game.form(*entry["gun"])
        for part in entry.get("parts", []):
            fit(game, form, game.form(*part))
        game.view("First")
        game.run(f"fw {game.form('Fallout4.esm', '02B52A')}", "set gamehour to 12", "player.setangle x -20", "!wait 2")
        state = gun(game)
        done.append(f"{name}: parts {state.get('parts')}")
        if "hip" in entry["poses"]:
            game.run("!press SecondaryAttack 0.3", "!wait 0.8")     # raises the gun
            rig.picture(game, f"{name}-hip")
        if "aimed" in entry["poses"]:
            game.run("!press SecondaryAttack 6", "!wait 2")
            rig.picture(game, f"{name}-aimed")
            game.run("!wait 5")
    return " | ".join(done)


@check("newguns-activate", fault=stat("actionpoints", 0))
def activate(game, kit):
    """Does the weapon bench, and the armor bench, open with this gun in hand? Says what the player was doing if not."""
    import os
    plain = os.environ.get("NEWGUNS_NO_PATCH")      # without the patch each gun still takes the round its mod gave it
    guns = (("P320 (installed)", ("SigSauerP320.esp", "000F9B"), (MUNITIONS, "000FAF")),
            ("Five-seveN", FIVE, ("Fallout4.esm", "01F276") if plain else FIVE_AMMO),
            ("AN-94", AN, ("MWAN94.esp", "006455") if plain else AN_AMMO))
    found = []

    def now():
        s = game.state()
        return f"drawn {s['drawn']}, gun state {s['gun_state']}, menus {[m for m in s['menus'] if 'Menu' in m and m not in ('HUDMenu', 'ButtonBarMenu')]}"

    def attempt(label, bench, x, y):
        game.run(f"player.setpos x {x}", f"player.setpos y {y}", "player.setangle z 0", "player.setangle x 25", "!wait 2")
        before = now()
        game.run(f"{game.form('Fallout4.esm', bench)}.activate player", "!wait 8")
        after = now()
        opened = "ExamineMenu" in game.state()["menus"]
        found.append(f"{label}: {'OPENED' if opened else 'did not open'} (before: {before}; after: {after})")
        if opened:
            game.run('cgf "UI.CloseMenu" "ExamineMenu"', "!wait 4")
        return opened

    for name, weapon, ammo in guns:
        take(game, weapon, ammo)
        if not attempt(f"{name}, gun out", "1AB704", -752, -254):
            game.run("!press ReadyWeapon 1.5", "!wait 4")
            attempt(f"{name}, holstered", "1AB704", -752, -254)
    return " | ".join(found)
