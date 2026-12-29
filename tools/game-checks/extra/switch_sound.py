"""The click when the fire mode changes, as far as the plugin's log can tell. Whether it sounds right takes ears.

python check.py --file extra/switch_sound.py ..."""
import re

from checks import Wrong, check, modes_said, mp5, replaced
from session import CantTell

PISTOL, PISTOL_AMMO = ("Fallout4.esm", "004822"), ("Fallout4.esm", "01F276")       # 10mm, semi-auto as it comes


def played(game):
    """The length of each click so far, 0 if the game had no file or no sound output for it."""
    return [int(n) for n in re.findall(r"played switch sound \w+, length (\d+)", game.log("SelectFire") or "")]


def without_sounds(log):
    return lambda name: re.sub(r"played switch sound.*", "", log(name) or "")


def one_too_many(log):
    return lambda name: (log(name) or "") + "played switch sound 00000000, length 1\n" * (log(name) or "").count("has no select fire receiver")


@check("switch-sound", fault=replaced("log", without_sounds))
def switching(game, kit):
    mp5(game)
    modes, sounds = len(modes_said(game)), len(played(game))
    for _ in range(4):
        game.settle()
        game.run("!press 78", "!wait 1")
    modes, new = len(modes_said(game)) - modes, played(game)[sounds:]
    if modes != 4:
        raise CantTell(f"4 presses of N changed the mode {modes} times")
    if len(new) != 4:
        raise Wrong(f"4 changes of the fire mode played {len(new)} clicks.")
    if not all(new):
        raise CantTell(f"the game took the sound 4 times, but gives these lengths: {new}. The PC may have no sound output.")
    return f"4 changes of the fire mode played 4 clicks, with lengths {new}."


@check("switch-sound-one-mode", fault=replaced("log", one_too_many))
def one_mode(game, kit):
    game.hold(game.form(*PISTOL), game.form(*PISTOL_AMMO), 100)
    refused = lambda: (game.log("SelectFire") or "").count("has no select fire receiver")
    before, sounds = refused(), len(played(game))
    game.settle()
    game.run("!press 78", "!wait 1")
    if refused() == before:
        raise CantTell("the plugin didn't say that the 10mm has one fire mode")
    if new := len(played(game)) - sounds:
        raise Wrong(f"N on a gun with one fire mode played {new} clicks.")
    return "N on a gun with one fire mode stays silent."
