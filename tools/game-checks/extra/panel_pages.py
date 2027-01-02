"""Pictures of every page of the inventory panel (plugins/ui/field-inventory 0.11.0), and whether its log has errors.

python check.py --file extra/panel_pages.py ...      Set RIG_PICTURES to the folder for the pictures."""
import contextlib
import pathlib
import re
import sys

from checks import M4, Wrong, check, m4

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

RIGHT, DOWN, Q = 39, 40, 81
GEAR = [("Fallout4.esm", "023736"), ("Fallout4.esm", "0EEBED"), ("Fallout4.esm", "033779")]


def rig():
    if (here := str(pathlib.Path(__file__).parent)) not in sys.path:
        sys.path.append(here)
    import rig as tools
    return tools


@contextlib.contextmanager
def bad_line(game, kit):
    """Checks that an error in the log would be noticed."""
    errors.append("made up")
    try:
        yield
    finally:
        errors.remove("made up")


errors = []


@check("panel-pages", fault=bad_line, left="Look at the pictures.")
def pages(game, kit):
    tools = rig()
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    m4(game)
    game.run(*(f"player.additem {game.form(*g)} 3" for g in GEAR), "!wait 1")
    since = len(game.log("FieldInventory") or "")
    with tools.panel(game):
        game.run("!wait 4")
        tools.picture(game, "gear")
        tools.keys(game, Q)
        game.run("!wait 2")
        tools.picture(game, "attachments")
        for name, more in ("status", ()), ("data", ("workshops", "stats")), ("map", ()), ("radio", ()):
            tools.keys(game, RIGHT)
            game.run("!wait 3")
            tools.picture(game, name)
            for sub in more:
                tools.keys(game, Q)
                game.run("!wait 1.5")
                tools.picture(game, sub)
    with tools.panel(game):         # last, because Rig's own screen takes the keys from here on
        for _ in range(2):
            tools.keys(game, Q)
            game.run("!wait 2")
        tools.picture(game, "rig")
    log = game.log("FieldInventory")[since:]
    found = errors + [line for line in log.splitlines() if re.search(r"\[error\]|Error:|model failed|could not", line, re.I)]
    if found:
        raise Wrong(f"The panel's log has {len(found)} errors, first: {found[0]}")
    return "All pages open without errors in the log."
