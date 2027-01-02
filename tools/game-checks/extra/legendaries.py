"""Is the legendary mechanic gone? For IronManNoLegendaries.esp (tools/legendary) and the guns that lost the featured item mark.

python check.py --file extra/legendaries.py ..."""
import contextlib

from checks import CantTell, Wrong, check, replaced
from session import MENUS

FULL_SCREEN = "ExamineMenu"
CHANCES = {"ChanceLegendary": "16556E", "LL_EpicChance_Standard": "03F1E4", "LL_EpicChance_Boss": "05F430",
           "LL_EpicChance_VendorBase": "240102", "LL_EpicChance_VendorSpecialist": "240103", "LL_EpicChance_Armor_Boss": "247555"}
# Each opened the full-screen view before. The first two are changed by IronManNoLegendaries.esp, the others by WeaponBalance.esp.
GUNS = {"Junk Jet": ("Fallout4.esm", "0E942B"), "Shishkebab": ("Fallout4.esm", "0FA2FB"), "Deliverer": ("Fallout4.esm", "0DC8E7"),
        "Broadsider": ("Fallout4.esm", "0FD11B"), "Decapitalist": ("ironmanguns.esp", "1739A7")}
BEACON = "Fallout4.esm", "065DEC"       # the homing beacon of a quest, which keeps the mark
PISTOL, TWO_SHOT = ("Fallout4.esm", "004822"), ("Fallout4.esm", "1CC2AD")
TUMBA = "Tumba_Gunner_Collection.esp"
BOSS, SHOTGUN, LAUNCHER, SHELLS = (TUMBA, "000A59"), (TUMBA, "000947"), (TUMBA, "000948"), ("Fallout4.esm", "01F673")
ENEMIES = {"raiders": "184756", "feral ghouls": "165569"}      # lists that only held legendary ones


@contextlib.contextmanager
def calm(game):
    """Spawned enemies don't fight: a fight leaves a fade on the screen or the player elsewhere for the next run."""
    game.run("tcai")
    try:
        yield
    finally:
        game.run("tcai", "!wait 3")


def spawn(game, form, count):
    """New actors from a list or a person. Asks again if none showed up."""
    for _ in range(3):
        before = {a["id"] for a in game.actors()}
        game.run(f"player.placeatme {form} {count}", "!wait 4")
        if new := [a for a in game.actors() if a["id"] not in before]:
            return new
    return []


@contextlib.contextmanager
def chance_back(game, kit):
    game.run("set ChanceLegendary to 10")
    try:
        yield
    finally:
        game.run("set ChanceLegendary to 0")


@check("legendary-chance", fault=chance_back)
def chances(game, kit):
    found = {name: game.number(f"getglobalvalue {name}") for name in CHANCES}
    if left := {n: v for n, v in found.items() if v}:
        raise Wrong("Legendary drops still have a chance: " + ", ".join(f"{n} {v:g}" for n, v in left.items()) + ".")
    return f"All {len(found)} chances for a legendary drop or enemy are 0."


def opens(game, form):
    """Gives the player one of these: does the game show it on the whole screen? Takes it away again."""
    if set(game.state()["menus"]) - MENUS:
        raise CantTell("a menu was open before")
    had = game.number(f"player.getitemcount {form}")
    game.run(f"player.additem {form} 1", "!wait 1.5")
    shown = FULL_SCREEN in game.state()["menus"]
    if shown:
        game.run(f'cgf "UI.CloseMenu" "{FULL_SCREEN}"', "!wait 2")
    if game.number(f"player.getitemcount {form}") != had + 1:
        raise CantTell("the player didn't get it")
    game.run(f"player.removeitem {form} 1", "!wait 0.5")
    return shown


def beacon_instead(game, kit):
    return replaced("form", lambda form: lambda *id: form(*(BEACON if id == GUNS["Deliverer"] or id == PISTOL else id)))(game, kit)


@check("legendary-pickup", fault=beacon_instead)
def pickup(game, kit):
    shown = [name for name, id in GUNS.items() if opens(game, game.form(*id))]
    if shown:
        raise Wrong(f"Getting these still opens the full-screen view: {', '.join(shown)}.")
    return f"None of {len(GUNS)} guns opens the full-screen view when you get it: {', '.join(GUNS)}."


def named(actors):
    return lambda: [{**a, "name": "Legendary " + a["name"]} for a in actors()]


@check("legendary-enemies", fault=replaced("actors", named), last=True)
def enemies(game, kit):
    seen = []
    for kind, number in ENEMIES.items():
        with calm(game):
            new = spawn(game, game.form("Fallout4.esm", number), 3)
            if new:
                game.run(*(f"{a['id']}.disable" for a in new), "!wait 0.5")
        if not new:
            raise CantTell(f"no {kind} came from the list")
        seen += [a["name"] for a in new]
    if bad := [n for n in seen if "legendary" in n.lower()]:
        raise Wrong(f"The lists for legendary enemies still give {', '.join(sorted(set(bad)))}.")
    return f"The lists for legendary enemies give normal ones: {', '.join(sorted(set(seen)))}."


@check("legendary-part", fault=beacon_instead)
def part(game, kit):
    """A quest or script that still hands out a legendary gun gives a plain one."""
    form = game.form(*PISTOL)
    game.run(f"player.removeitem {form} 99", "!wait 0.5")
    if opens(game, form):
        raise Wrong("Getting a 10mm pistol opens the full-screen view.")
    plain = game.hold(form, game.form("Fallout4.esm", "01F276"), 90)     # enough 10mm rounds for any magazine it rolls
    game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {form} {game.form(*TWO_SHOT)}', "!wait 2")
    s = game.state()
    if FULL_SCREEN in s["menus"]:
        game.run(f'cgf "UI.CloseMenu" "{FULL_SCREEN}"', "!wait 2")
        raise Wrong("A gun with the Two-Shot part opens the full-screen view.")
    if not s["gun"] or game.form(*TWO_SHOT) not in str(s["gun"]["parts"]):
        raise CantTell("the Two-Shot part didn't go onto the pistol")
    if s["gun"]["damage"] != plain["damage"]:
        raise Wrong(f"The Two-Shot part still changes the damage: {plain['damage']} before, {s['gun']['damage']} after.")
    return f"A gun with the Two-Shot part stays a plain one, with the same damage of {plain['damage']}."


def launcher_instead(game, kit):
    return replaced("form", lambda form: lambda *id: form(*(LAUNCHER if id == SHOTGUN else id)))(game, kit)


@check("unique-boss", fault=launcher_instead, last=True)
def boss(game, kit):
    """The Gunner boss who had the D-38 Shell Launcher, a quarantined gun, carries the normal shotgun with shells for it."""
    with calm(game):
        new = spawn(game, game.form(*BOSS), 1)
        if not new:
            raise CantTell("the boss didn't appear")
        count = lambda id: game.number(f"{new[0]['id']}.getitemcount {game.form(*id)}")
        gun, shells, launcher = count(SHOTGUN), count(SHELLS), count(LAUNCHER)
        game.run(f"{new[0]['id']}.disable", "!wait 0.5")
    if launcher or not gun or not shells:
        raise Wrong(f"The boss has {launcher:g} D-38, {gun:g} Heavy Shotguns and {shells:g} shotgun shells.")
    return f"The boss has a Heavy Shotgun and {shells:g} shotgun shells, and no D-38."
