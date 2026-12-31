"""Which guns the player and NPCs can use in and out of power armor (Power Armor Weapons 0.2.1 or newer, and the
IronManPowerArmor.esp that tools/power-armor-guns/give_lmgs.py makes).

python check.py --file extra/power_armor_guns.py ..."""
import contextlib
import re

from checks import M4, RIFLE_AMMO, Wrong, check, wrong_item
from session import HOME, MENUS, OPEN, CantTell

MENUS.add("PowerArmorHUDMenu")      # the game keeps it open after someone has been in a suit once, and it takes no keys

# One of the game's own suits, a Brotherhood T-60 without a fusion core. It is always loaded, so it has a fixed number and can be
# brought to the player. A new one gets a number that nothing tells.
SUIT = "Fallout4.esm", "1E2343"
POWER_ARMOR = "Fallout4.esm", "04D8A1"      # the keyword ArmorTypePower, on what one wears in a suit
ZEKE, BAR = ("Fallout4.esm", "048622"), ("[BFV]M1918BAR.esp", "000F99")      # he wears a T-60
PISTOL, LMG, MINIGUN = ("Fallout4.esm", "004822"), ("mwimgolf34.esp", "000F99"), ("Fallout4.esm", "01F669")


def held(game):
    gun = game.state()["gun"]
    return gun["id"] if gun else None


def said(game):
    return (game.log("PowerArmorWeapons") or "").splitlines()


def ask(game, who, question):
    """The number a console function answers. Other lines can stand around it, because the game prints the conditions of people nearby too."""
    name = question.split()[0]
    found = re.findall(rf"(?im)^{name}\b[^\n]*>>\s*(-?[\d.]+)", game.run(f"{who}.{question}")[0])
    if not found:
        raise CantTell(f"no answer to {who}.{question}")
    return float(found[-1])


def place(game, base):
    """Puts someone next to the player and returns their reference. placeatme doesn't print it."""
    before = {a["id"] for a in game.actors()}
    game.run(f"player.placeatme {game.form(*base)} 1", "!wait 3")
    new = [a["id"] for a in game.actors() if a["id"] not in before and a["id"].startswith("FF")]
    if len(new) != 1:
        raise CantTell(f"{len(new)} people appeared instead of one")
    return new[0]


def wears_suit(game):
    return ask(game, "player", f"wornhaskeyword {game.form(*POWER_ARMOR)}") > 0


def suit_is_on(game, wanted, seconds):
    """Waits until the player is in a suit or out of it, and the animation has ended. False if that didn't happen."""
    for _ in range(seconds * 2):
        if wears_suit(game) == wanted:
            game.run("!wait 3")
            return True
        game.run("!wait 0.5")
    return False


def switch(game, wanted, *steps, script):
    """Gets in or out the way a player does. If that doesn't work, a script does it, so that the guns can be checked anyway.
    Returns what to add to the result."""
    game.run(*steps)
    if suit_is_on(game, wanted, 15):
        return ""
    answer = game.run(script)[0]
    if suit_is_on(game, wanted, 10):
        return f" {'Activating the suit' if wanted else 'Holding the activate key'} did nothing, so a script got the player {'in' if wanted else 'out'}."
    raise CantTell(f"the player didn't get {'into' if wanted else 'out of'} the suit, and the script neither: {answer!r}")


@contextlib.contextmanager
def in_suit(game):
    """Gets into a suit two meters in front of the player, and out again. Activating one that stands on top of the player does nothing. Gives a list with what went differently."""
    suit = game.form(*SUIT)
    notes = []
    game.ready(OPEN)
    game.run(f"{suit}.enable", "!wait 0.5", f"{suit}.moveto player", f"player.setpos x {HOME[0] - 140}", f"player.setangle z {OPEN}", "!wait 2")
    try:
        notes.append(switch(game, True, f"{suit}.activate player", script=f'player.cf "Actor.SwitchToPowerArmor" {suit}'))
        yield notes
    finally:
        if wears_suit(game):
            notes.append(switch(game, False, "!press Activate 2", script='player.cf "Actor.SwitchToPowerArmor" None'))
        game.run(f"{suit}.disable", "!wait 0.5")


def takes(game, gun):
    """Asks for a gun the way a script does, and says whether it is still in hand two seconds later."""
    form = game.form(*gun)
    game.run(f"player.additem {form} 1", "!wait 0.5", f"player.equipitem {form}", "!wait 3")
    return held(game) == form


def expect(game, gun, name, wanted, where):
    got = takes(game, gun)
    if got != wanted:
        raise Wrong(f"{where}, the player {'kept' if got else 'lost'} the {name}.")


def heavy_needs_suit(game):
    """MCM's "who needs power armor", for the player. The plugin logs it when it reads the settings. Switched off, a minigun stays in hand on foot."""
    found = re.findall(r"Restrict: player (\w+)", "\n".join(said(game)))
    return not found or found[-1] not in ("false", "0")


@check("small-guns-in-power-armor", fault=wrong_item(PISTOL, LMG), left="Energy pistols with and without a stock, and NPCs in a fight.")
def small(game, kit):
    before = len(said(game))
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    with in_suit(game) as notes:
        if held(game) == game.form(*M4):
            raise Wrong("The M4A1 stayed in hand after getting into power armor.")
        expect(game, PISTOL, "10mm pistol", False, "In power armor")
        expect(game, LMG, "MG 34", True, "In power armor")
        expect(game, MINIGUN, "minigun", True, "In power armor")
    limit = heavy_needs_suit(game)
    if limit and held(game) == game.form(*MINIGUN):
        raise Wrong("The minigun stayed in hand after getting out of power armor.")
    expect(game, MINIGUN, "minigun", not limit, "On foot")
    expect(game, PISTOL, "10mm pistol", True, "On foot")
    lines = [line.split("] ")[-1] for line in said(game)[before:] if "unequipped" in line]
    return f"Getting in puts the M4A1 away. In the suit, the 10mm pistol doesn't stay in hand, the MG 34 and the minigun do. {'Getting out puts the minigun away.' if limit else 'On foot the minigun stays too, because the MCM switch that requires a suit for heavy weapons is off for the player.'}{''.join(notes)} Log: {'; '.join(lines)}."


@check("npc-small-guns-in-power-armor", fault=wrong_item(M4, LMG), left="A fight against someone in power armor.")
def npc(game, kit):
    before, zeke = len(said(game)), place(game, ZEKE)
    try:
        game.run("!wait 5")
        bar, rifle = game.form(*BAR), game.form(*M4)
        if ask(game, zeke, f"getitemcount {bar}") < 1:
            raise Wrong("Zeke doesn't carry the BAR.")
        game.run(f"{zeke}.additem {rifle} 1", "!wait 0.5", f"{zeke}.equipitem {rifle}", "!wait 4")
        if ask(game, zeke, f"getequipped {rifle}"):
            raise Wrong("Zeke kept the M4A1 in hand, although he wears power armor and carries a BAR.")
    finally:
        game.run(f"{zeke}.disable", "!wait 1")
    lines = [line.split("] ")[-1] for line in said(game)[before:] if "too small" in line]
    if not lines:
        raise CantTell("Zeke never had the M4A1 in hand, so there was nothing to take away")
    return f"Zeke carries a BAR in his suit, and an M4A1 is taken out of his hands. Log: {'; '.join(lines)}."
