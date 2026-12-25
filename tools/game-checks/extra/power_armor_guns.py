"""Which guns the player can use in and out of power armor (Power Armor Weapons, 0.2.0 or newer).

python check.py --file extra/power_armor_guns.py ..."""
import contextlib

from checks import M4, RIFLE_AMMO, Wrong, check
from session import CantTell

SUIT = "Fallout4.esm", "181520"     # a complete suit that a Brotherhood soldier wears
PISTOL, LMG, MINIGUN = ("Fallout4.esm", "004822"), ("mwimgolf34.esp", "000F99"), ("Fallout4.esm", "01F669")
upside_down = {"on": False}


@contextlib.contextmanager
def swapped(game, kit):
    """Expects the opposite."""
    upside_down["on"] = True
    try:
        yield
    finally:
        upside_down["on"] = False


def held(game):
    gun = game.state()["gun"]
    return gun["id"] if gun else None


def said(game):
    return (game.log("PowerArmorWeapons") or "").splitlines()


@contextlib.contextmanager
def in_suit(game):
    """Puts a suit in front of the player and gets in, then out again."""
    core = game.form("Fallout4.esm", "075FE4")
    game.run(f"player.additem {core} 1", f"player.placeatme {game.form(*SUIT)} 1", "!wait 3", "!press Activate 0.2", "!wait 9")
    if game.number("player.getav powerarmorbattery") <= 0:
        raise CantTell("the player isn't in power armor")
    try:
        yield
    finally:
        game.run("!press Activate 2", "!wait 9")


def takes(game, gun):
    """Asks for a gun the way a script does, and says whether it is still in hand two seconds later."""
    form = game.form(*gun)
    game.run(f"player.additem {form} 1", "!wait 0.5", f"player.equipitem {form}", "!wait 3")
    return held(game) == form


def expect(game, gun, name, wanted, where):
    got = takes(game, gun)
    if got != (wanted != upside_down["on"]):
        raise Wrong(f"{where}, the player {'kept' if got else 'lost'} the {name}.")


@check("small-guns-in-power-armor", fault=swapped)
def small(game, kit):
    before = len(said(game))
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    with in_suit(game):
        if (held(game) == game.form(*M4)) != upside_down["on"]:
            raise Wrong("The M4A1 stayed in hand after getting into power armor.")
        expect(game, PISTOL, "10mm pistol", False, "In power armor")
        expect(game, LMG, "MG 34", True, "In power armor")
        expect(game, MINIGUN, "minigun", True, "In power armor")
    if held(game) == game.form(*MINIGUN):
        raise Wrong("The minigun stayed in hand after getting out of power armor.")
    expect(game, PISTOL, "10mm pistol", True, "On foot")
    lines = [line.split("] ")[-1] for line in said(game)[before:] if "unequipped" in line]
    return f"Getting in puts the M4A1 away. In the suit, the 10mm pistol doesn't stay in hand, the MG 34 and the minigun do. Getting out puts the minigun away. Log: {'; '.join(lines)}."
