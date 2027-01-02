"""Our own page at the weapon workbench (plugins/ui/field-inventory 0.11.0, bWeapons=1 in FieldInventory.ini).

python check.py --file extra/weapon_bench.py --list <a list with that ini> ...

Set RIG_PICTURES to a folder to keep pictures of the page."""
import contextlib
import json
import pathlib
import re
import sys

from checks import M4, Wrong, check, m4
from session import CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

LEFT, RIGHT, DOWN, UP, E, TAB, P = 37, 39, 40, 38, 69, 9, 80
BENCH = "Fallout4.esm", "1AB704"        # the room's own, at -752, -144. Its user stands south of it and looks north.
PLUGIN, SUPPRESSOR = M4[0], ("000081", "000057")        # the part, and the item it is while it's off the gun
# Every kind of scrap, by the editor IDs in Fallout4.esm: steel, adhesive, screws, aluminum, oil, plastic, rubber, springs, gears, copper, wood, leather,
# glass, ceramic, lead, nuclear, cloth, fiberglass, bone, circuitry, fiber optics, crystal, acid, antiseptic, fertilizer, cork, ballistic fiber, asbestos, gold, silver, concrete
SCRAP = "0731A4 1BF72E 069081 06907A 1BF732 06907F 106D98 069082 06907E 06907C 0731A3 0AEC64 069085 0AEC5E 0AEC63 069086 0AEC5F 0AEC61 0AEC5D 06907B 069087 06907D 1BF72D 1BF72F 1BF730 0AEC60 0AEC5B 0AEC5C 0AEC62 0AEC66 106D99".split()
deaf = {"on": False}


@contextlib.contextmanager
def deaf_page(game, kit):
    """The page gets every key but E, so nothing is built."""
    deaf["on"] = True
    try:
        yield
    finally:
        deaf["on"] = False


def rig():
    if (here := str(pathlib.Path(__file__).parent)) not in sys.path:
        sys.path.append(here)
    import rig as tools
    return tools


def said(game, since=0):
    return (game.log("FieldInventory") or "")[since:]


def page(game):
    sent = re.findall(r"bench: sent (\{.*\})", said(game))
    if not sent:
        raise CantTell("the bench page was never sent anything")
    return json.loads(sent[-1])


@contextlib.contextmanager
def bench(game):
    """Opens the workbench, and leaves it the way a player does."""
    since = len(said(game))
    for y in (-254, -234, -274):
        game.run("player.setpos x -752", f"player.setpos y {y}", "player.setangle z 0", "player.setangle x 25", "!wait 1", f"{game.form(*BENCH)}.activate player")
        for _ in range(10):
            game.run("!wait 1")
            if "bench: opened" in said(game, since) or "bench: the game's own" in said(game, since):
                break
        if "ExamineMenu" in game.state()["menus"]:
            break
    if "ExamineMenu" not in game.state()["menus"]:
        raise CantTell("the workbench didn't open")
    if "bench: opened" not in said(game, since):
        raise Wrong("The game's own menu opened instead of our page.")
    game.run("!wait 1")
    try:
        yield
    finally:
        rig().keys(game, TAB, TAB)
        game.run("!wait 3")
        if "ExamineMenu" in game.state()["menus"]:
            game.run('cgf "UI.CloseMenu" "ExamineMenu"', "!wait 3")
            deaf["stuck"] = True


def ready(game, *items):
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    gun = m4(game)
    game.run(*(f"player.additem {i} 1" for i in items), *(f"player.additem {game.form('Fallout4.esm', s)} 50" for s in SCRAP), "!wait 1")
    return gun


def step(game, frm, to):
    rig().keys(game, *([DOWN] * (to - frm) if to > frm else [UP] * (frm - to)))
    game.run("!wait 0.7")


def build(game, wanted, picture):
    """Goes to the first mod that `wanted` accepts, in any slot, and builds it. Returns the page before, the slot's number and the mod."""
    tools, slots = rig(), len(page(game)["slots"])
    for slot in range(slots):
        now = page(game)
        if now["slot"] != slot:
            step(game, now["slot"], slot)
            now = page(game)
        if now["slot"] != slot:
            raise Wrong(f"The page went to slot {now['slot']} instead of {slot}.")
        at = next((i for i, m in enumerate(now["mods"]) if wanted(m)), None)
        if at is None:
            continue
        tools.keys(game, E)
        game.run("!wait 0.7")
        fitted = next((i for i, m in enumerate(now["mods"]) if m["fitted"]), 0)
        step(game, fitted, at)
        game.run("!wait 1.5")
        before = page(game)
        if before["mod"] != at:
            raise Wrong(f"The game chose mod {before['mod']} instead of {at}, {before['mods'][at]['name']}.")
        tools.picture(game, picture + "-chosen")
        if not deaf["on"]:
            tools.keys(game, E)
        game.run("!wait 2")
        tools.picture(game, picture + "-built")
        return before, slot, before["mods"][at]
    raise CantTell("no slot offers such a mod: " + "; ".join(s["name"] for s in page(game)["slots"]))


@contextlib.contextmanager
def no_gun(game, kit):
    deaf["bare"] = True
    try:
        yield
    finally:
        deaf["bare"] = False


@check("bench-opens", fault=no_gun, left="Look at the page: does it look like the approved picture?")
def opens(game, kit):
    deaf["stuck"] = False
    ready(game)
    if deaf.get("bare"):
        game.run("player.unequipall", "player.removeallitems", "!wait 1")
    with bench(game):
        now = page(game)
        game.run("!wait 3")
        rig().picture(game, "bench-open")
    if not now["now"] or not now["guns"] or len(now["slots"]) < 3 or not now["mods"]:
        raise Wrong(f"The page shows {len(now['guns'])} guns, {len(now['slots'])} slots and {len(now['mods'])} mods.")
    if len(now["guns"]) != 1:
        raise Wrong(f"The player has one gun, but the page lists {len(now['guns'])}: {', '.join(g['name'] for g in now['guns'][:5])}.")
    if deaf["stuck"]:
        raise Wrong("Tab doesn't leave the workbench.")
    game.run("!wait 2")
    place = game.state()["place"]
    game.run("!press Back 1", "!wait 1.5")
    if game.state()["place"] == place:
        raise Wrong("The player can't walk after leaving the workbench.")
    return f"The page lists {len(now['guns'])} gun, {len(now['slots'])} slots and {len(now['mods'])} mods for {now['slots'][now['slot']]['name']}. Tab leaves, and the player can walk."


@check("bench-loose-mod", fault=deaf_page)
def loose(game, kit):
    """A suppressor the player carries goes on without materials."""
    item, part = game.form(PLUGIN, SUPPRESSOR[1]), game.form(PLUGIN, SUPPRESSOR[0])
    ready(game, item)
    with bench(game):
        _, slot, mod = build(game, lambda m: m["loose"] and m["id"] == int(part, 16), "bench-loose")
        after = page(game)
    m4(game)
    parts = game.state()["gun"]["parts"]
    left = int(game.number(f"player.getitemcount {item}"))
    if part not in parts or left:
        raise Wrong(f"The suppressor isn't on the M4A1, which has {parts}, and {left} are in the bag.")
    if not next((m["fitted"] for m in after["mods"] if m["id"] == mod["id"]), False):
        raise Wrong(f"{mod['name']} is on the gun, but the page doesn't show it as fitted.")
    return f"{mod['name']} goes on from the bag, and the page shows it on the gun."


@check("bench-build", fault=deaf_page)
def materials(game, kit):
    """A mod built from materials."""
    ready(game)
    old = game.state()["gun"]["parts"]
    with bench(game):
        before, slot, mod = build(game, lambda m: m["can"] and not m["loose"] and not m["fitted"] and not any(p["locked"] for p in m["perks"]), "bench-build")
        then, needs = before["then"], before["needs"]
    m4(game)
    parts, wanted = game.state()["gun"]["parts"], f"{mod['id']:08X}"
    if wanted not in parts:
        raise Wrong(f"{mod['name']} ({wanted}) isn't on the M4A1. It had {old} and now has {parts}.")
    if not needs or not then:
        raise Wrong(f"{mod['name']} was built, but the page showed the requirements {needs} and {'a' if then else 'no'} preview.")
    with bench(game):
        step(game, page(game)["slot"], slot)
        fitted = [m["name"] for m in page(game)["mods"] if m["fitted"]]
    if fitted != [mod["name"]]:
        raise Wrong(f"After opening the bench again, the page shows {fitted} on the gun instead of {mod['name']}.")
    return f"{mod['name']} was built for {', '.join(f'''{n['need']} {n['name']}''' for n in needs)} and is on the gun."


@check("bench-own-menu", fault=no_gun, left="Look at the picture: which slots does the game's menu show?")
def own(game, kit):
    """P gives way to the game's own menu."""
    ready(game)
    with bench(game):
        first = page(game)
        rig().keys(game, P)
        game.run("!wait 2")
        rig().picture(game, "bench-own-menu")
        after = game.state()["menus"]
    if "ExamineMenu" not in after:
        raise Wrong(f"P closed the game's menu as well: {after}")
    return f"The game's menu is open after P. Our page had {len(first['slots'])} slots."
