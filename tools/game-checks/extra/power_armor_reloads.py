"""Reloads of the big guns in power armor with rounds still in the magazine. Leaves the player in power armor, so run it last or alone.

python check.py --file extra/power_armor_reloads.py ..."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import SHOOTER, Wrong, check, replaced      # noqa: E402
from parts_and_reloads import in_hand, only_one         # noqa: E402
from session import MENUS, OPEN, CantTell               # noqa: E402

SUIT = "Fallout4.esm", "17FB09"         # a T-45 with all its pieces and a fusion core, as in extra/power_armor_guns.py
# Guns with a partial reload of ours that Power Armor Weapons allows in power armor
BIG = {"M249 SAW": ("CombinedArmsNV.esp", "0178D6"), "M1918 BAR": ("DakBAR.esp", "000F9D"), "Bren Mk1": ("FOLON_Bren.esp", "000F99"),
       "M244": ("CW-NVLMG.esp", "000073"), "AI AX50": ("AX50.esp", "000F99"), "Barrett M82A1": ("CWM82.esp", "000742")}
ENOUGH = 350        # rounds to reload from. The count includes those in the gun, and a belt can hold 200.
MARKER = SHOOTER       # someone to place: the console doesn't say which number a new object got
WORN = "Fallout4.esm", "04D8A1"         # the keyword ArmorTypePower, on what one wears in a suit
MENUS.add("PowerArmorHUDMenu")      # it stays open and takes no keys, so ready() may ignore it


def in_power_armor(game):
    """Asks for what the player wears, because the game can list the gauges of the suit long after they got out."""
    said = answers_to("player.wornhaskeyword", game.run(f"player.wornhaskeyword {game.form(*WORN)}")[0])
    if not said:
        raise CantTell("no answer to whether the player wears power armor")
    return said[-1] > 0


def answers_to(command, said):
    """The numbers in the lines that this command itself printed. The game mixes in conditions of people nearby, such as
    "Is Weapon/Magic Out >> 0.00", so the last number can be someone else's."""
    name = re.search(r"(\w+)(?: |$)", command.split(".", 1)[-1])[1]
    return [float(n) for n in re.findall(rf"(?im)^{name}\b[^\n]*>>\s*(-?[\d.]+)", said)]


def own_numbers(game):
    """Makes game.number, which counts items too, read only the command's own line where there is one."""
    plain = type(game).number

    def number(command):
        found = answers_to(command, game.run(command)[0])
        return found[-1] if found else plain(game, command)
    game.number = number


def place_suit(game, say):
    """Puts a suit in front of the player and returns its reference, or None. New numbers go up, so it lies between those of
    two people placed before and after it, or close to them."""
    suit, marker = game.form(*SUIT), game.form(*MARKER)

    def someone():
        known = {a["id"] for a in game.actors()}
        game.run(f"player.placeatme {marker} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in known and a["base"] == marker]
        if new:
            game.run(f"{new[0]}.disable")
        return new
    game.run("tcai")
    try:
        ends = someone()
        game.run(f"player.placeatme {suit} 1 130 0", "!wait 3")
        ends += someone()
    finally:
        game.run("tcai")
    if not ends:
        say("Nobody appeared, so the number of the suit isn't known")
        return None
    low, high = min(int(e, 16) for e in ends), max(int(e, 16) for e in ends)
    refs = [f"{n:08X}" for n in range(low - 30, high + 60)][:600]
    for i in range(0, len(refs), 60):
        some = refs[i:i + 60]
        for ref, said in zip(some, game.run(*(f"{r}.getisid {suit}" for r in some))):
            if 1 in answers_to("x.getisid", said):
                say(f"The suit is {ref}, people placed around it: {ends}")
                return ref
    say(f"No suit from {refs[0]} to {refs[-1]}, people placed around it: {ends}")
    return None


def enter(game, say=print):
    """Places a suit next to the player and gets them in."""
    if in_power_armor(game):
        return
    game.ready(OPEN)
    own_numbers(game)
    ref = place_suit(game, say)
    ways = [("activate", f"{ref}.activate player"), ("SwitchToPowerArmor", f'player.cf "Actor.SwitchToPowerArmor" {ref}')] if ref else []
    # The suit stands in front of the player, so the real key works too.
    for name, command in [*ways, ("the Activate key", "!press Activate 0.2")]:
        if name.startswith("the"):
            game.ready(OPEN)
            game.run("player.setangle x 5", "!wait 1")
        game.run(command)
        for _ in range(20):
            game.run("!wait 1")
            if in_power_armor(game):
                game.run("!wait 5")
                say(f"Got into {ref} with {name}. Menus now: {game.state()['menus']}")
                return
        say(f"{name} didn't get the player into {ref}")
    raise CantTell(f"the player didn't get into the suit {ref}")


def partly_fired(game, gun):
    """The gun in hand in power armor, up to three rounds gone, fired one at a time. Returns full, left."""
    only_one(game, gun)
    ammo = in_hand(game, gun)["ammo"]
    if ammo == "00000000":
        raise CantTell("it came without ammo")
    game.carry(ammo, 300)
    if game.state()["gun"]["loaded"] < game.state()["gun"]["capacity"]:     # in one go: hold() gives a reload only four seconds
        game.settle(20)
        game.run("!press ReadyWeapon", "!wait 1")
        game.settle(20)
    full = game.hold(gun, ammo, 300)["loaded"]
    if full < 2:
        raise CantTell(f"it holds only {full} round, so there is no partial reload")
    for _ in range(3):
        if game.state()["gun"]["loaded"] < 2:
            break
        game.shots()
        game.run("!wait 1")     # a bolt action works its bolt
        game.settle()
    left = game.state()["gun"]["loaded"]
    if not 0 < left < full:
        raise CantTell(f"it had {left} of {full} rounds after the shots")
    game.carry(ammo, ENOUGH)
    return full, left


def reloaded(game, name, states, full, left):
    """Says how the reload went, from the states after R. Raises Wrong if the magazine isn't full."""
    if not in_power_armor(game):
        raise CantTell("the player wasn't in power armor any more")
    after, busy = states[-1]["gun"], [s["time"] for s in states if s["gun_state"] == 4]
    if not after or after["loaded"] < full:
        raise Wrong(f"The {name} didn't reload with {left} of {full} rounds left: it has {after and after['loaded']}, {states[-1]['time'] - states[0]['time']:.0f} seconds after R.")
    return f"The {name} goes from {left} to {after['loaded']} rounds" + (f" in about {busy[-1] - busy[0]:.1f} seconds." if busy else ", but no reload was seen.")


@check("tac-reload-pa-big", fault=replaced("carry", lambda carry: lambda item, count: carry(item, 1 if count == ENOUGH else count)),
       left="Watch the hands once during such a reload.")
def reload_in_armor(game, kit):
    """All the guns, or those whose names are in kit."""
    enter(game)
    said, wrong, unknown = [], [], []
    for name, gun in BIG.items():
        if any(n in kit for n in BIG) and name not in kit:
            continue
        try:
            full, left = partly_fired(game, game.form(*gun))
            said.append(reloaded(game, name, game.watch(11, first=("!press ReadyWeapon",)), full, left))
        except Wrong as error:
            wrong.append(str(error))
        except CantTell as error:
            unknown.append(f"{name}: {error}")
    if wrong:
        raise Wrong(" ".join(["In power armor:", *wrong, *said, *unknown]))
    if unknown:
        raise CantTell(" ".join(["In power armor:", *unknown, *said]))
    return " ".join(["In power armor:", *said])
