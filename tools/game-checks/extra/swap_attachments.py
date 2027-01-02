"""The attachments page of the inventory panel (plugins/ui/field-inventory 0.10.0): real keys on the page, then a look at the gun.

python check.py --file extra/swap_attachments.py ...

Set RIG_PICTURES to a folder to keep pictures of the page."""
import contextlib
import json
import pathlib
import re
import sys

from checks import M4, Wrong, check, m4
from session import CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

DOWN, A, E = 40, 65, 69
PLUGIN = M4[0]
# The part and the item it is while it's off the gun.
STANDARD_MUZZLE, SUPPRESSOR = ("000031", "00004B"), ("000081", "000057")
STANDARD_MAGAZINE, BIG_MAGAZINE, GRIP = ("00000D", "000007"), ("00008C", "000062"), ("000086", "00005C")
deaf = {"on": False}


@contextlib.contextmanager
def deaf_page(game, kit):
    """The page gets every key but E."""
    deaf["on"] = True
    try:
        yield
    finally:
        deaf["on"] = False


def rig():
    """rig.py has the tools for pages. Imported late, because check.py would count its checks as this file's."""
    if (here := str(pathlib.Path(__file__).parent)) not in sys.path:
        sys.path.append(here)
    import rig as tools
    return tools


def form(game, id):
    return game.form(PLUGIN, id)


def count(game, id):
    return int(game.number(f"player.getitemcount {form(game, id)}"))


def ready(game, *items, guns=1):
    """Only the M4A1, as it comes or with what earlier checks left on it, a few rounds short, and these items."""
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    if guns > 1:
        game.run(f"player.additem {game.form(*M4)} {guns}", "!wait 0.5")
    m4(game)
    game.run(*(f"player.additem {form(game, i)} 1" for i in items), "!wait 1")
    game.shots()
    gun = game.state()["gun"]
    if not gun or not gun["loaded"] or gun["loaded"] >= gun["capacity"]:
        raise CantTell(f"the M4A1 should be a few rounds short, but it is {gun}")
    return gun


def page(game):
    said = re.findall(r"attachments: (\{.*\})", game.log("FieldInventory") or "")
    if not said:
        raise CantTell("the attachments page was never sent")
    return json.loads(said[-1])


def choose(game, part, picture=None):
    """Opens the page for the gun in hand, goes to a part, or with None to the first Take off, and presses E."""
    tools = rig()
    if deaf["on"]:
        picture = None          # the pictures of the real swap have the same names
    since = len(game.log("FieldInventory") or "")
    with tools.panel(game):
        tools.keys(game, A)
        game.run("!wait 0.7")
        if "attachments: " not in game.log("FieldInventory")[since:]:
            raise CantTell("A didn't open the attachments page")
        lines = [(p["id"], point) for point in page(game)["points"] for p in point["parts"] + ([{"id": None}] if point["off"] else [])]
        wanted = part and int(form(game, part), 16)
        at = next((n for n, (id, _) in enumerate(lines) if id == wanted), None)
        if at is None:
            raise Wrong(f"The page doesn't offer {part or 'to take anything off'}. It has {page(game)}.")
        tools.keys(game, *[DOWN] * at)
        if picture:
            tools.picture(game, picture + "-before")
        if not deaf["on"]:
            tools.keys(game, E)
        game.run("!wait 1")
        if picture:
            tools.picture(game, picture + "-after")
    game.run("!wait 2")
    said = game.log("FieldInventory")[since:]
    # Opening the panel also empties the slot of a gun that an earlier check took away. Only what comes after the swap counts.
    if re.search(r"\bfit [0-9A-F]{8} on .*slot 0 emptied", said, re.DOTALL):
        raise Wrong("The gun lost its weapon slot.")
    return game.state()["gun"]


def same_rounds(before, after):
    if after["ammo"] != before["ammo"] or after["carried"] != before["carried"]:        # the loaded rounds are among the carried ones
        raise Wrong(f"The player had {before['carried']} rounds and now has {after['carried']}.")


@check("swap-muzzle", fault=deaf_page, left="Look at the gun: is the suppressor on it, in first and third person?")
def muzzle(game, kit):
    """With a second M4A1 in the bag, which has to stay as it is."""
    before = ready(game, SUPPRESSOR[1], guns=2)
    returned = count(game, STANDARD_MUZZLE[1])
    after = choose(game, SUPPRESSOR[0], "swap-muzzle")
    if not after or form(game, SUPPRESSOR[0]) not in after["parts"] or form(game, STANDARD_MUZZLE[0]) in after["parts"]:
        raise Wrong(f"The suppressor isn't on the M4A1 in hand, which is {after}.")
    if len(after["parts"]) != len(before["parts"]):
        raise Wrong(f"The M4A1 had the parts {before['parts']} and now has {after['parts']}.")
    if (left := count(game, SUPPRESSOR[1])) or count(game, STANDARD_MUZZLE[1]) != returned + 1:
        raise Wrong(f"The bag has {left} suppressors and {count(game, STANDARD_MUZZLE[1])} standard muzzles. It should have 0 and {returned + 1}.")
    if after["loaded"] != before["loaded"]:
        raise Wrong(f"The swap changed the loaded rounds from {before['loaded']} to {after['loaded']}.")
    same_rounds(before, after)
    if (guns := int(game.number(f"player.getitemcount {game.form(*M4)}"))) != 2:
        raise Wrong(f"The player had 2 M4A1s and now has {guns}.")
    game.run("!wait 1")
    copies = re.findall(rf"{game.form(*M4)} stack \d+: \d+ carried, (.*?), parts (.*)", game.log("FieldInventory"))
    if not any(state == "not equipped" and form(game, SUPPRESSOR[0]) not in parts for state, parts in copies[-2:]):
        raise Wrong(f"The M4A1 in the bag was changed as well: {copies[-2:]}.")
    return f"The suppressor goes on the M4A1 in hand, the standard muzzle goes into the bag, the {after['loaded']} loaded rounds stay, and the M4A1 in the bag is as before."


@check("swap-magazine", fault=deaf_page)
def magazine(game, kit):
    before = ready(game, BIG_MAGAZINE[1])
    after = choose(game, BIG_MAGAZINE[0])
    if not after or form(game, BIG_MAGAZINE[0]) not in after["parts"] or after["capacity"] <= before["capacity"]:
        raise Wrong(f"The 60-round magazine isn't on the M4A1, which had room for {before['capacity']} and is now {after}.")
    same_rounds(before, after)
    if after["loaded"] != before["loaded"]:
        raise Wrong(f"The new magazine loaded the gun: {before['loaded']} rounds before, {after['loaded']} after.")
    full = m4(game)
    if full["loaded"] != after["capacity"]:
        raise Wrong(f"After a reload the M4A1 has {full['loaded']} of {after['capacity']} rounds.")
    back = choose(game, STANDARD_MAGAZINE[0])
    same_rounds(full, back)
    if form(game, STANDARD_MAGAZINE[0]) not in back["parts"] or back["loaded"] != back["capacity"] or back["capacity"] != before["capacity"]:
        raise Wrong(f"With the standard magazine back on, the M4A1 is {back}.")
    if not game.shots():
        raise Wrong("The M4A1 doesn't fire after the swaps.")
    return (f"The M4A1 goes from {before['capacity']} to {after['capacity']} rounds and back. It keeps its {after['loaded']} loaded rounds until a reload, "
            f"and the {after['carried']} carried rounds stay the same.")


@check("swap-take-off", fault=deaf_page)
def take_off(game, kit):
    """Puts a foregrip on with the game's own function, and takes it off on the page."""
    gun = game.form(*M4)
    ready(game)
    game.run(f"player.unequipitem {gun}", "!wait 0.7", f'player.cf "ObjectReference.AttachModToInventoryItem" {gun} {form(game, GRIP[0])}', "!wait 0.7")
    m4(game)
    if form(game, GRIP[0]) not in game.state()["gun"]["parts"]:
        raise CantTell("the foregrip didn't go on")
    after = choose(game, None)
    while after and form(game, GRIP[0]) in after["parts"] and not deaf["on"]:
        now = len(after["parts"])
        after = choose(game, None)              # another point may come before the rail
        if after and len(after["parts"]) == now and form(game, GRIP[0]) in after["parts"]:
            break
    if not after or form(game, GRIP[0]) in after["parts"] or count(game, GRIP[1]) != 1:
        raise Wrong(f"The foregrip isn't in the bag. The gun is {after}, and the bag has {count(game, GRIP[1])}.")
    return "The foregrip comes off and goes into the bag."


@contextlib.contextmanager
def no_fight(game, kit):
    deaf["peace"] = True
    try:
        yield
    finally:
        deaf["peace"] = False


@check("swap-locked", fault=no_fight)
def locked(game, kit):
    ready(game, SUPPRESSOR[1])
    with contextlib.nullcontext() if deaf.get("peace") else rig().fight(game):
        after = choose(game, SUPPRESSOR[0])
    if form(game, SUPPRESSOR[0]) in after["parts"] or not count(game, SUPPRESSOR[1]):
        raise Wrong("A suppressor went on in a fight.")
    return "In a fight the page opens, but nothing can be swapped."
