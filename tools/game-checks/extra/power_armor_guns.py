"""Which guns the player can use in and out of power armor (Power Armor Weapons, 0.2.0 or newer).

python check.py --file extra/power_armor_guns.py ..."""
import contextlib
import re

from checks import M4, RIFLE_AMMO, Wrong, check, wrong_item
from session import CantTell

SUIT = "Fallout4.esm", "17FB09"     # a T-45 with all its pieces and a fusion core
PISTOL, LMG, MINIGUN = ("Fallout4.esm", "004822"), ("mwimgolf34.esp", "000F99"), ("Fallout4.esm", "01F669")


def held(game):
    gun = game.state()["gun"]
    return gun["id"] if gun else None


def said(game):
    return (game.log("PowerArmorWeapons") or "").splitlines()


@contextlib.contextmanager
def in_suit(game):
    """Gets into a suit that stands next to the player, and out again."""
    placed = game.run(f"player.placeatme {game.form(*SUIT)} 1", "!wait 3")[0]
    suit = re.search(r"\bFF[0-9A-F]{6}\b", placed, re.I)
    if not suit:
        raise CantTell(f"no suit was placed: {placed!r}")
    game.run(f"{suit[0]}.activate player", "!wait 10")
    if game.number("player.getav powerarmorbattery") <= 0:
        raise CantTell("the player didn't get into the suit")
    try:
        yield
    finally:
        game.run("!press Activate 2", "!wait 10")


def takes(game, gun):
    """Asks for a gun the way a script does, and says whether it is still in hand two seconds later."""
    form = game.form(*gun)
    game.run(f"player.additem {form} 1", "!wait 0.5", f"player.equipitem {form}", "!wait 3")
    return held(game) == form


def expect(game, gun, name, wanted, where):
    got = takes(game, gun)
    if got != wanted:
        raise Wrong(f"{where}, the player {'kept' if got else 'lost'} the {name}.")


@check("small-guns-in-power-armor", fault=wrong_item(PISTOL, LMG), left="Energy pistols with and without a stock, and what NPCs in power armor do.")
def small(game, kit):
    before = len(said(game))
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    with in_suit(game):
        if held(game) == game.form(*M4):
            raise Wrong("The M4A1 stayed in hand after getting into power armor.")
        expect(game, PISTOL, "10mm pistol", False, "In power armor")
        expect(game, LMG, "MG 34", True, "In power armor")
        expect(game, MINIGUN, "minigun", True, "In power armor")
    if held(game) == game.form(*MINIGUN):
        raise Wrong("The minigun stayed in hand after getting out of power armor.")
    expect(game, MINIGUN, "minigun", False, "On foot")
    expect(game, PISTOL, "10mm pistol", True, "On foot")
    lines = [line.split("] ")[-1] for line in said(game)[before:] if "unequipped" in line]
    return f"Getting in puts the M4A1 away. In the suit, the 10mm pistol doesn't stay in hand, the MG 34 and the minigun do. Getting out puts the minigun away. Log: {'; '.join(lines)}."
