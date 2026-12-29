"""The click when the fire mode changes, as far as the plugin's log can tell. Whether it sounds right takes ears.

python check.py --file extra/switch_sound.py ..."""
import re

from checks import Wrong, check, modes_said, mp5, replaced
from session import CantTell

REVOLVER, MAGNUM_AMMO = ("Fallout4.esm", "0CE97D"), ("Fallout4.esm", "09221C")       # .44, no random automatic receiver as on the 10mm


def played(game):
    """How many clicks the game took so far."""
    return len(re.findall(r"played switch sound \w+", game.log("SelectFire") or ""))


def lengths(game):
    """The length of each click so far, 0 if the game never loaded its file."""
    return [int(n) for n in re.findall(r"switch sound length (\d+)", game.log("SelectFire") or "")]


def without_sounds(log):
    return lambda name: re.sub(r"played switch sound.*", "", log(name) or "")


def one_too_many(log):
    return lambda name: (log(name) or "") + "played switch sound 00000000\n" * (log(name) or "").count("has no select fire receiver")


@check("switch-sound", fault=replaced("log", without_sounds))
def switching(game, kit):
    mp5(game)
    modes, sounds, heard = len(modes_said(game)), played(game), len(lengths(game))
    for _ in range(4):
        game.settle()
        game.run("!press 78", "!wait 1.5")
    modes, new, found = len(modes_said(game)) - modes, played(game) - sounds, lengths(game)[heard:]
    if modes != 4:
        raise CantTell(f"4 presses of N changed the mode {modes} times")
    if new != 4:
        raise Wrong(f"4 changes of the fire mode played {new} clicks.")
    if len(found) != 4 or not all(found):
        raise CantTell(f"the game took the sound 4 times, but gives these lengths: {found}. The PC may have no sound output.")
    return f"4 changes of the fire mode played 4 clicks, with lengths {found}."


@check("switch-sound-one-mode", fault=replaced("log", one_too_many))
def one_mode(game, kit):
    game.hold(game.form(*REVOLVER), game.form(*MAGNUM_AMMO), 100)
    refused = lambda: (game.log("SelectFire") or "").count("has no select fire receiver")
    before, sounds = refused(), played(game)
    game.settle()
    game.run("!press 78", "!wait 1")
    if refused() == before:
        raise CantTell("the plugin didn't say that the .44 has one fire mode")
    if new := played(game) - sounds:
        raise Wrong(f"N on a gun with one fire mode played {new} clicks.")
    return "N on a gun with one fire mode stays silent."
