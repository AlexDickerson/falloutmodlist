"""The Interactions plugin, as far as a test can drive it without a real keyboard.

python check.py --file extra/interactions.py ... --list changes.json

The list needs the Interactions mod and leaves out the mods it replaces. The sex change check also needs the Quick Start
(tools/gear-test-cell/quickstart.py) and Console Bridge 0.6.9 or newer.

The second prompt button can't be pressed from here: Console Bridge's !press doesn't reach it, only a real key does, which
brings the window to the front. These were done by hand on December 30, 2026, not by this file:
  Equip on a loose gun and armor; Eat, Drink, Use and a plant; Take on a book, a quest note and an owned item;
  Equip from a box and a body with a lower row selected; an owned box counts as theft; Trade and Inventory;
  Fill bottle; a laser on a radio; who hears a suppressed shot."""
import re

from checks import M4, RIFLE_AMMO, Wrong, check, replaced

BOTTLE, GAS_CAN = ("Fallout4.esm", "0DF221"), ("Fallout4.esm", "059B33")
SPOT = -496, -424           # where the thing is put
BACK = 130                  # how far the player steps back from it
QUICK_PERK = "249F55"       # the game's own perk for filling bottles, which the plugin gives out


def without(command):
    """A game that doesn't hear one kind of command."""
    return replaced("run", lambda run: lambda *lines: run(*[line for line in lines if command not in line] or ["!wait 0.1"]))


def silent():
    return replaced("log", lambda log: lambda plugin: "")


@check("interactions-loaded", fault=silent())
def loaded(game, kit):
    log = game.log("Interactions") or ""
    wrong = [line for line in log.splitlines() if "] [E]" in line or "] [W]" in line]
    if wrong:
        raise Wrong(f"Interactions.log has {len(wrong)} warnings or errors, first: {wrong[0]}")
    if "prompts ready, 8 entries" not in log:
        raise Wrong("Interactions.log doesn't say that the prompts are ready with 8 entries.")
    found = re.search(r"things that react to hits: (\d+) of glass, (\d+) ceramic, (\d+) with fuel, (\d+) with nitrogen, (\d+) radios", log)
    if not found or not all(int(n) > 0 for n in found.groups()):
        raise Wrong("Interactions.log doesn't count breakable things of every kind.")
    perk = game.form("IronManInteractions.esp", "000800")
    have = [game.number(f"player.hasperk {perk}"), game.number(f"player.hasperk {QUICK_PERK}")]
    if have != [1, 1]:
        raise Wrong(f"The player should have the plugin's perk and the bottle perk, but the ranks are {have}.")
    return f"Ready with 8 entries, both perks given; glass, ceramic, fuel, nitrogen, radios: {', '.join(found.groups())}."


def shoot_at_feet(game, thing):
    """Puts the thing on the floor, steps back, fires one shot down at it. Returns what the plugin logged."""
    gun = game.form(*M4)
    game.hold(gun, game.form(*RIFLE_AMMO), 90)
    old = len(game.log("Interactions") or "")
    game.run(f"player.setpos x {SPOT[0]}", f"player.setpos y {SPOT[1]}", "!wait 0.7", f"player.placeatme {game.form(*thing)} 1", "!wait 1",
             f"player.setpos y {SPOT[1] + BACK}", "player.setangle z 180", "player.setangle x 40", "!wait 1")
    game.run("!press PrimaryAttack 0.1", "!wait 3")
    game.run("player.setangle x 0", "!wait 0.5")
    return (game.log("Interactions") or "")[old:]


@check("interactions-glass", fault=without("!press PrimaryAttack"))
def glass(game, kit):
    said = shoot_at_feet(game, BOTTLE)
    if not re.search(r"by the player, kind 1\b", said):
        raise Wrong(f"A shot at a glass bottle broke nothing. The plugin said: {said.strip() or 'nothing'}")
    return "A shot bottle broke as glass."


@check("interactions-fuel", fault=without("!press PrimaryAttack"))
def fuel(game, kit):
    said = shoot_at_feet(game, GAS_CAN)
    if not re.search(r"by the player, kind 3\b", said):
        raise Wrong(f"A shot at a gas canister did nothing. The plugin said: {said.strip() or 'nothing'}")
    game.run("player.resethealth", "!wait 1")
    return "A shot gas canister burst."


@check("interactions-sexchange", fault=without("sexchange"), last=True)
def sexchange(game, kit):
    game.form("IronManQuickStart.esp", "000800")        # its quest: can't tell without the Quick Start
    male = lambda: game.number("player.getissex male")
    before = male()
    game.run('cgf "IronManQuickStart.RunCommand" "player.sexchange"', "!wait 5")
    after = male()
    game.run('cgf "IronManQuickStart.RunCommand" "player.sexchange"', "!wait 5")
    if after == before:
        raise Wrong("The Quick Start's command didn't change the player's sex.")
    return "The first command changed the player's sex. A second command was sent to restore it."
