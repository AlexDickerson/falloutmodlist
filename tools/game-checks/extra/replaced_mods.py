"""What our plugins took over from small mods: the reload of an empty gun (Magazines 0.6.0, for Manual Reload), recoil that stays
and less spread while aiming (Weapon Strength 0.5.0, for two RobCo Patcher files), and sneaking in power armor (Power Armor
Weapons 0.3.0, for No Sneaking in Power Armor). Run it with those mods switched off, or it can't tell who did it.

python check.py --file extra/replaced_mods.py ..."""
import contextlib
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from auto_reload import down_to_one, last_round, setting, swapped, tell     # noqa: E402
from checks import Wrong, check, in_mode, m4                                # noqa: E402
from power_armor_guns import in_suit                                        # noqa: E402
from session import OPEN, CantTell                                          # noqa: E402


@check("empty-trigger", fault=swapped, alone=True, left="Whether the click sounds right.")
def trigger(game, kit):
    """The last round and then the trigger on the empty gun, with the setting off."""
    gun = m4(game)
    if "no longer reloads an empty gun by itself" not in (game.log("Magazines") or ""):
        raise Wrong("Magazines didn't stop the game's own reload, or another mod did it first.")
    with setting(game, False):
        down_to_one(game)
        _, after = last_round(game, 4)
        after += game.watch(4, first=("!press PrimaryAttack 0.1", "!wait 0.5", "!press PrimaryAttack 1"))
        if after[-1]["gun"]["loaded"] or any(s["gun_state"] == 4 for s in after):
            raise Wrong(f"The empty M4A1 reloaded without the reload key: {tell(after)}.")
        game.run("!press ReadyWeapon", "!wait 6")
        if (now := game.state()["gun"]["loaded"]) != gun["capacity"]:
            raise Wrong(f"The M4A1 holds {now} rounds after R instead of {gun['capacity']}.")
    return f"The M4A1 stays empty after its last round and when the trigger is pulled, and R then loads {now} rounds."


pull_down = {"on": False}


@contextlib.contextmanager
def pulled_down(game, kit):
    pull_down["on"] = True
    try:
        yield
    finally:
        pull_down["on"] = False


@check("recoil-stays", fault=pulled_down)
def recoil(game, kit):
    """How far the view is up right after a burst, and three seconds later. The fault brings it back down, as the game used to."""
    said = re.findall(r"aim: recoil (.*) on (\d+) aim models, spread while aiming x([\d.]+) on (\d+)", game.log("WeaponStrength") or "")
    if not said:
        raise CantTell("Weapon Strength logged nothing about aim, so it is older than 0.5.0")
    if "stays" not in said[-1][0] or not int(said[-1][1]) or float(said[-1][2]) != 0.1 or not int(said[-1][3]):
        raise Wrong(f"Weapon Strength changed something else: {said[-1]}.")
    m4(game)
    game.ready(OPEN)
    in_mode(game, "full auto")
    game.settle()
    game.run("player.setangle x 0", "!wait 0.5")
    before = game.number("player.getangle x")
    game.run("!press PrimaryAttack 0.8", "!wait 0.3")
    up = before - game.number("player.getangle x")
    if pull_down["on"]:
        game.run("player.setangle x 0")
    game.run("!wait 3")
    later = before - game.number("player.getangle x")
    game.run("player.setangle x 0")
    if up < 0.3:
        raise CantTell(f"the burst moved the view by only {up:.2f} degrees")
    if later < 0.8 * up:
        raise Wrong(f"The view went up {up:.2f} degrees in a burst and came back to {later:.2f} by itself.")
    return f"A burst moves the view up by {up:.2f} degrees, and three seconds later it is still at {later:.2f}. {said[-1][1]} aim models keep their recoil, {said[-1][3]} have a tenth of the spread while aiming."


def counts(game):
    return re.findall(r"Sneak skill counts x([\d.]+)", game.log("PowerArmorWeapons") or "")


def sneaking(game, percent):
    game.run(f'cgf "MCM.SetModSettingInt" "PowerArmorWeapons" "iPercent:Sneaking" {percent}', "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")


@contextlib.contextmanager
def full_skill(game, kit):
    sneaking(game, 100)
    try:
        yield
    finally:
        sneaking(game, 50)


@check("sneak-in-power-armor", fault=full_skill, alone=True, left="How soon enemies notice the player in a suit.")
def sneak(game, kit):
    if "power armor doesn't make sneaking harder" in (game.log("PowerArmorWeapons") or ""):
        raise Wrong("Power Armor Weapons didn't find the place where the game works out the Sneak skill.")
    before = len(counts(game))
    with in_suit(game) as notes:
        inside = counts(game)[before:]
    outside = counts(game)[before:]
    if inside != ["0.5"] or outside != ["0.5", "1"]:
        raise Wrong(f"The Sneak skill should count half in the suit and in full after it, but counted {inside} in it and {outside} by the end.")
    return f"In the suit, half of the Sneak skill counts, and all of it after getting out.{''.join(notes)}"
