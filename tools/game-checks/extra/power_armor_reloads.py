"""Reloads of the big guns in power armor with rounds still in the magazine.

python check.py --file extra/power_armor_reloads.py ..."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import Wrong, check, replaced           # noqa: E402
from parts_and_reloads import in_hand, only_one     # noqa: E402
from power_armor_guns import in_suit, wears_suit    # noqa: E402
from session import OPEN, CantTell                  # noqa: E402

# Guns with a partial reload of ours that Power Armor Weapons allows in power armor
BIG = {"M249 SAW": ("IronManGuns.esp", "0758D6"), "M1918 BAR": ("IronManGuns.esp", "015F99"), "Bren Mk1": ("FOLON_Bren.esp", "000F99"),
       "M244": ("CW-NVLMG.esp", "000073"), "AI AX50": ("IronManGuns.esp", "04AF99"), "Barrett M82A1": ("IronManGuns.esp", "091742")}
ENOUGH = 350        # rounds to reload from. The count includes those in the gun, and a belt can hold 200.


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


def partly_fired(game, gun):
    """The gun in hand in power armor, a few rounds gone. Returns full, left."""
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
    for seconds in 0.1, 0.1, 0.1, 0.3, 0.6:     # a short pull doesn't always fire the Bren, so a longer one if no round is gone
        loaded = game.state()["gun"]["loaded"]
        if loaded < 2 or seconds > 0.1 and loaded < full:
            break
        game.shots(seconds)
        game.run("!wait 1")     # a bolt action works its bolt
        game.settle()
    left = game.state()["gun"]["loaded"]
    if not 0 < left < full:
        raise CantTell(f"it had {left} of {full} rounds after the shots")
    game.carry(ammo, ENOUGH)
    return full, left


def reloaded(game, name, states, full, left):
    """Says how the reload went, from the states after R. Raises Wrong if the magazine isn't full."""
    if not wears_suit(game):
        raise CantTell("the player wasn't in power armor any more")
    after, busy = states[-1]["gun"], [s["time"] for s in states if s["gun_state"] == 4]
    if not after or after["loaded"] < full:
        raise Wrong(f"The {name} didn't reload with {left} of {full} rounds left: it has {after and after['loaded']}, {states[-1]['time'] - states[0]['time']:.0f} seconds after R.")
    return f"The {name} goes from {left} to {after['loaded']} rounds" + (f" in about {busy[-1] - busy[0]:.1f} seconds." if busy else ", but no reload was seen.")


@check("tac-reload-pa-big", fault=replaced("carry", lambda carry: lambda item, count: carry(item, 1 if count == ENOUGH else count)),
       left="Watch the hands once during such a reload.")
def reload_in_armor(game, kit):
    """All the guns, or those whose names are in kit."""
    own_numbers(game)
    game.ready(OPEN)
    said, wrong, unknown = [], [], []
    with in_suit(game):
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
