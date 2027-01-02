"""The radial menu (plugins/ui/field-inventory 0.22.0): hold the favorites key, point, let go. Also the keys 5 and 6.

python check.py --file extra/radial_menu.py ...      Set RIG_PICTURES to the folder for the pictures."""
import contextlib
import importlib
import pathlib
import re
import sys

from checks import M4, MP5, Wrong, check
from session import CantTell

N, FIVE = 78, 53
# The M9: a 10mm can get an automatic receiver, and then it is a primary.
PISTOL, KNIFE, FRAG = ("combinedarmsnv.esp", "00A94A"), ("Fallout4.esm", "0913CA"), ("Fallout4.esm", "0EEBED")
STIMPAK = ("Fallout4.esm", "023736")
# Mouse counts a second, right and down.
POINT = {"second primary": (0, -600), "sidearm": (520, -300), "melee weapon": (520, 300), "Stimpak": (0, 600), "grenade": (-520, 300), "first primary": (-520, -300)}
turned = {"on": False}


def other(name):
    if (here := str(pathlib.Path(__file__).parent)) not in sys.path:
        sys.path.append(here)
    return importlib.import_module(name)


@contextlib.contextmanager
def wrong_way(game, kit):
    """Points the other way."""
    turned["on"] = True
    try:
        yield
    finally:
        turned["on"] = False


def wheel_key(game):
    """The game's favorites may be on another key than Q."""
    found = re.findall(r"radial menu: key (\d+),", game.log("FieldInventory") or "")
    if not found or found[-1] == "0":
        raise CantTell("the log names no key for the radial menu")
    return int(found[-1])


def choose(game, name, during=()):
    right, down = (n * (-1 if turned["on"] else 1) for n in POINT[name])
    game.run(f"!press {wheel_key(game)} 5", "!wait 0.6", f"!turn {right} {down} 0.4", "!wait 0.8", *during)


def let_go(game):
    game.run("!wait 6")


def has(game, item):
    return game.number(f"player.getitemcount {game.form(*item)}")


@check("radial-menu", fault=wrong_way, left="Look at the pictures.")
def radial_menu(game, kit):
    keys, rig = other("weapon_keys"), other("rig")
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    try:
        keys.fill_slots(game)
        game.run(f"player.additem {game.form(*FRAG)} 2", f"player.equipitem {game.form(*FRAG)}", f"player.additem {game.form(*STIMPAK)} 3", "!wait 2")
        game.reload()
        since = len(game.log("FieldInventory"))
        log = lambda: game.log("FieldInventory")[since:]
        for name, item in ("first primary", M4), ("second primary", MP5), ("sidearm", PISTOL), ("melee weapon", KNIFE), ("first primary", M4):
            heading = game.state()["look"]
            choose(game, name)
            turned["on"] or rig.picture(game, "radial-" + name.replace(" ", "-"))
            if (now := game.state()["look"]) != heading:
                raise Wrong(f"The view turned while the menu was open: {heading}, then {now}.")
            let_go(game)
            if not keys.in_hand(game, item) or not game.state()["drawn"]:
                raise Wrong(f"Pointing at the {name} doesn't bring it up. The log says: {re.findall(r'radial menu: .*|weapon key: .*', log())[-4:]}")
        if "radial menu: time at" not in log() or log().count("time at") != log().count("time back to normal"):
            raise Wrong("Time didn't slow down, or didn't come back.")

        game.run(f"!press {wheel_key(game)} 1", "!wait 2")
        if not game.state()["drawn"] or not keys.in_hand(game, M4):
            raise Wrong("Letting go without pointing changes something.")

        fires = lambda: (game.log("SelectFire") or "").count("will be drawn in mode")
        before = fires()
        choose(game, "second primary", (f"!press {N}", "!wait 0.5"))
        let_go(game)
        if fires() != before + 1:
            raise Wrong("N doesn't switch the fire mode of the gun that is pointed at.")

        game.run("player.damageactorvalue health 30", "!wait 0.5")
        count = has(game, STIMPAK)
        choose(game, "Stimpak")
        turned["on"] or rig.picture(game, "radial-stimpak")
        let_go(game)
        if has(game, STIMPAK) != count - 1:
            raise Wrong("Pointing at the Stimpak doesn't use one.")
        game.run("player.damageactorvalue health 30", f"!press {FIVE}", "!wait 2")
        if has(game, STIMPAK) != count - 2:
            raise Wrong("Key 5 doesn't use a Stimpak.")

        menus = game.state()["menus"]
        if "FavoritesMenu" in menus:
            raise Wrong("The game's own favorites are open as well.")
        if found := re.findall(r".*(?:\[error\]|Error:|model failed).*", log()):
            raise Wrong(f"The log has {len(found)} errors, first: {found[0]}")
    finally:
        game.run(*(f"{p}.enable" for p in people), "!wait 1")
    return "The favorites key opens the radial menu, each weapon comes up when it is pointed at, time slows and comes back, N switches the chosen gun's mode, and Stimpaks work from the menu and from key 5."
