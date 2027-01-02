"""Our own pages at the armor, chemistry and cooking stations (plugins/ui/field-inventory 0.11.0, all switches in
[Workbench] of FieldInventory.ini on). Runs the checks of weapon_bench.py as well, whose tools it uses.

python check.py --file extra/stations.py --list <a list with that ini> ...

Set RIG_PICTURES to a folder to keep pictures of the pages."""
import contextlib
import math
import pathlib
import sys

if (here := str(pathlib.Path(__file__).parent)) not in sys.path:
    sys.path.append(here)
import weapon_bench as wb
from checks import Wrong, check
from session import CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

# where the station stands in the test room, how its user is turned, and the game's menu for it
STATIONS = {"armor": ("Fallout4.esm", "1A0B77", -888, -240, 270, "ExamineMenu"),
            "chemistry": ("GearTest.esp", "000B6C", -1180, -270, 270, "CookingMenu"),
            "cooking": ("GearTest.esp", "000BB1", -1160, -130, 270, "CookingMenu")}
ARMOR = "Fallout4.esm", "11D3C3"        # Combat Armor Chest Piece
# Stimpak: blood pack (antiseptic and steel are in SCRAP). Stove: radroach meat, dirty and purified water, tato, carrot, squirrel bits.
STOCK = "052409 033106 0366BF 0366C0 09DCC4 0F742E 0366BC".split()


@contextlib.contextmanager
def station(game, name):
    """Opens one, and leaves it the way a player does."""
    plugin, ref, x, y, turn, menu = STATIONS[name]
    since = len(wb.said(game))
    for away in (110, 80, 140):
        game.run(f"player.setpos x {x - away * math.sin(math.radians(turn)):.0f}", f"player.setpos y {y - away * math.cos(math.radians(turn)):.0f}",
                 f"player.setangle z {turn}", "player.setangle x 25", "!wait 1", f"{game.form(plugin, ref)}.activate player")
        for _ in range(10):
            game.run("!wait 1")
            if "bench: opened" in wb.said(game, since) or "bench: the game's own" in wb.said(game, since):
                break
        if menu in game.state()["menus"]:
            break
    if menu not in game.state()["menus"]:
        raise CantTell(f"the {name} station didn't open, only {game.state()['menus']}")
    if "bench: opened" not in wb.said(game, since):
        raise Wrong("The game's own menu opened instead of our page.")
    game.run("!wait 1")
    try:
        yield
    finally:
        wb.rig().keys(game, wb.TAB, wb.TAB)
        game.run("!wait 3")
        if menu in game.state()["menus"]:
            game.run(f'cgf "UI.CloseMenu" "{menu}"', "!wait 3")
            wb.deaf["stuck"] = True


def stock(game, *more):
    wb.deaf["stuck"] = False
    game.run("player.unequipall", "player.removeallitems", "!wait 1",
             *(f"player.additem {game.form('Fallout4.esm', i)} 20" for i in STOCK + wb.SCRAP), *more, "!wait 1")


def make(game, name):
    """Makes the first thing that can be made, and compares what the page said with the player's bag."""
    stock(game)
    with station(game, name):
        first = wb.page(game)
        wb.rig().picture(game, f"{name}-open")
        if not first["slots"] or not any(s["count"] for s in first["slots"]):
            raise Wrong(f"The page lists {len(first['slots'])} kinds and no recipes.")
        for kind in range(len(first["slots"])):
            now = wb.page(game)
            wb.step(game, now["slot"], kind)
            now = wb.page(game)
            if len(now["mods"]) != now["slots"][kind]["count"]:
                raise Wrong(f"{now['slots'][kind]['now']} should have {now['slots'][kind]['count']} recipes, and the page lists {len(now['mods'])}.")
            at = next((i for i, m in enumerate(now["mods"]) if m["can"] and not any(p["locked"] for p in m["perks"])), None)
            if at is not None:
                break
        else:
            raise CantTell("nothing can be made from these materials")
        wb.rig().keys(game, wb.E)
        game.run("!wait 0.7")
        wb.step(game, 0, at)
        game.run("!wait 1.5")
        before = wb.page(game)
        wb.rig().picture(game, f"{name}-chosen")
        if not wb.deaf["on"]:
            wb.rig().keys(game, wb.E)
        game.run("!wait 2")
        after = wb.page(game)
        wb.rig().picture(game, f"{name}-made")
    thing, then = before["mods"][at], next((m for m in after["mods"] if m["id"] == before["mods"][at]["id"]), None)
    have = int(game.number(f"player.getitemcount {thing['id']:08X}"))
    if have <= thing["carried"]:
        raise Wrong(f"{thing['name']} wasn't made: {have} in the bag, {thing['carried']} before.")
    if not then or then["carried"] != have:
        raise Wrong(f"There are {have} {thing['name']} in the bag, and the page says {then and then['carried']}.")
    needs = [n for n in before["needs"] if n["need"] > 0]      # a free recipe still has one entry, "None", with nothing needed
    could = min(n["have"] // n["need"] for n in needs) if needs else 0
    if thing["makes"] % max(could, 1) or thing["makes"] < could:
        raise Wrong(f"The page says {thing['makes']} {thing['name']} can be made, but the materials are enough for {could} rounds.")
    if wb.deaf["stuck"]:
        raise Wrong(f"Tab doesn't leave the {name} station.")
    return f"{thing['name']} was made. {thing['carried']} carried before, {have} after, {thing['makes']} could be made."


@check("chemistry-makes", fault=wb.deaf_page, left="Look at the pictures.")
def chemistry(game, kit):
    return make(game, "chemistry")


@check("cooking-makes", fault=wb.deaf_page, left="Look at the pictures.")
def cooking(game, kit):
    return make(game, "cooking")


@check("armor-bench", fault=wb.deaf_page, left="Does the armor stand on a body, seen from the front?")
def armor(game, kit):
    """One mod built on a piece of armor."""
    stock(game, f"player.additem {game.form(*ARMOR)} 1")
    with station(game, "armor"):
        now = wb.page(game)
        game.run("!wait 4")
        wb.rig().picture(game, "armor-open")
        if len(now["guns"]) != 1 or not now["now"]:
            raise Wrong(f"The player has one piece of armor, but the page lists {len(now['guns'])}: {', '.join(g['name'] for g in now['guns'][:5])}.")
        before, slot, mod = wb.build(game, lambda m: m["can"] and not m["loose"] and not m["fitted"] and not any(p["locked"] for p in m["perks"]), "armor")
        after = wb.page(game)
    fitted = [m["name"] for m in after["mods"] if m["fitted"]]
    if fitted != [mod["name"]]:
        raise Wrong(f"{mod['name']} was built, and the page shows {fitted} on the armor.")
    if wb.deaf["stuck"]:
        raise Wrong("Tab doesn't leave the armor workbench.")
    told = {label: change for label, change in mod["changes"]}
    real = after["now"]["armor"] - before["now"]["armor"]
    if real and "Damage Threshold" in told and int(float(told["Damage Threshold"])) != real:
        raise Wrong(f"The list promised {told['Damage Threshold']} Damage Threshold, and it changed by {real}.")
    return f"{mod['name']} is on the armor. Damage Threshold changed by {real}, the list said {told.get('Damage Threshold', 'nothing')}."
