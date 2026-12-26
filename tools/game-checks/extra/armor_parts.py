"""Armor parts (tools/armor-mods): finishes give no protection, weight classes still do.

python check.py --file extra/armor_parts.py ..."""
import contextlib

from checks import Wrong, check
from session import CantTell

STANDARD, TREATED, STUDDED = "07BA3F", "182E65", "182E68"
LIGHT, MEDIUM, HEAVY = "182E69", "182E6C", "182E6F"
CHEST = "07B9C6"        # Leather Chest Piece
wrong_part = {"on": False}


@contextlib.contextmanager
def heavy_instead(game, kit):
    """Fits the heavy size whenever a finish is asked for, so a finish seems to protect."""
    wrong_part["on"] = True
    try:
        yield
    finally:
        wrong_part["on"] = False


def protection(game, *parts):
    """Ballistic and energy resistance of the player in a new leather chest piece with these parts and nothing else."""
    chest = game.form("Fallout4.esm", CHEST)
    game.run("player.unequipall", f"player.removeitem {chest} 99", "!wait 0.5", f"player.additem {chest} 1", "!wait 0.7")
    for part in parts:
        if wrong_part["on"] and part in (TREATED, STUDDED):
            part = HEAVY
        game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {chest} {game.form("Fallout4.esm", part)}', "!wait 0.7")
    game.run(f"player.equipitem {chest}", "!wait 1.5")
    if not game.number(f"player.getequipped {chest}"):
        raise CantTell("the chest piece isn't worn")
    return game.number("player.getav damageresist"), game.number("player.getav energyresist")


@check("armor-parts", fault=heavy_instead)
def armor_parts(game, kit):
    try:
        plain = protection(game, LIGHT, STANDARD)
        finishes = {name: protection(game, LIGHT, part) for name, part in (("Treated", TREATED), ("Studded", STUDDED))}
        heavy = protection(game, HEAVY, STANDARD)
    finally:
        game.run("player.unequipall", f"player.removeitem {game.form('Fallout4.esm', CHEST)} 99", "!wait 0.5")
    for name, found in finishes.items():
        if found != plain:
            raise Wrong(f"{name} leather protects {found[0]:g} ballistic and {found[1]:g} energy, plain leather {plain[0]:g} and {plain[1]:g}. They should be the same.")
    if heavy[0] - plain[0] != 20:
        raise Wrong(f"The heavy size adds {heavy[0] - plain[0]:g} ballistic protection, not 20.")
    return f"Treated and Studded leather protect like plain leather ({plain[0]:g} ballistic, {plain[1]:g} energy), and the heavy size adds 20."
