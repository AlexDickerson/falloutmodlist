"""The keys for the fire mode (N) and the ammo type (B) should work soon after a shot, in both views. In third person the game
keeps the gun in state 5, a ready pose, for about five seconds after a shot, and Select Fire 0.5.0 and Ammo Switch 0.1.1 ignore
their keys for so long. In first person it doesn't. Since Magazines 0.8.0, B chooses what the next reload loads. Each check fires ten shots, all in one view.

python check.py --file extra/switch_after_shot.py ..."""
import contextlib
import json

from checks import Wrong, check, in_mode, m4
from session import CantTell

AP_AMMO = "AmmoSwitch.esp", "000802"
SHOTS, SOON = 10, 1.5
wait = {"seconds": SOON}      # from letting go of the trigger to the key


@contextlib.contextmanager
def too_soon(game, kit):
    """Presses the key while the gun still fires. The plugins ignore that on purpose."""
    wait["seconds"] = 0.05
    try:
        yield
    finally:
        wait["seconds"] = SOON


def after_shots(game, view, name, key, plugin, words, before_each=lambda: None):
    """Fires single shots and presses the key after each. The plugin logs a line with these words when it switched."""
    switched, states = [], []
    for i in range(SHOTS):
        before_each()
        game.view(view)     # each time, because the game changes it by itself now and then
        game.settle()
        hold = (0.1, 1.0)[i % 2]
        lines = (game.log(plugin) or "").count(words)
        said = game.run(f"!press PrimaryAttack {hold}", f"!wait {hold + wait['seconds']}", "!state", f"!press {key}", "!wait 0.5")
        states.append(json.loads(said[2])["gun_state"])
        switched.append((game.log(plugin) or "").count(words) > lines)
    if not all(switched):
        raise Wrong(f"In {view.lower()} person, {name} did nothing {wait['seconds']} s after {switched.count(False)} of {SHOTS} single shots. "
                    f"Gun states then: {states}. Switched: {[int(s) for s in switched]}.")
    said = f"In {view.lower()} person, {name} switched {wait['seconds']} s after each of {SHOTS} single shots. Gun states then: {states}."
    if view == "Third" and 5 not in states:
        raise CantTell(f"{said} State 5 never came up, so that says nothing about it")
    return said


def both(view):
    @check(f"fire-mode-after-shot-{view.lower()}", fault=too_soon)
    def fire_mode(game, kit):
        m4(game)
        return after_shots(game, view, "N", 78, "SelectFire", "is now in", lambda: in_mode(game, "semi"))

    @check(f"ammo-after-shot-{view.lower()}", fault=too_soon)
    def ammo(game, kit):
        game.carry(game.form(*AP_AMMO), 200)
        m4(game)
        in_mode(game, "semi")
        return after_shots(game, view, "B", 66, "Magazines", "ammo choice for gun")


both("First")
both("Third")


HELD = {"seconds": 0.6}      # into a burst of 1.5 seconds


@contextlib.contextmanager
def after_the_burst(game, kit):
    """Presses N once the gun is quiet, when it does switch."""
    HELD["seconds"] = 9
    try:
        yield
    finally:
        HELD["seconds"] = 0.6


@check("fire-mode-while-firing", fault=after_the_burst)
def while_firing(game, kit):
    """The game would end an automatic burst as if it were a single shot, so N has to wait for the end."""
    m4(game)
    in_mode(game, "full auto")
    game.settle()
    lines = (game.log("SelectFire") or "").count("is now in")
    said = game.run("!press PrimaryAttack 1.5", f"!wait {HELD['seconds']}", "!state", "!press 78", "!wait 0.5", "!state", "!wait 1.5", "!state")
    at, later, end = (json.loads(said[i]) for i in (2, 5, 7))
    rounds = [s["gun"]["loaded"] for s in (at, later, end)]
    if (game.log("SelectFire") or "").count("is now in") != lines or not end["gun"]["automatic"]:
        raise Wrong(f"N switched the mode {HELD['seconds']} s after the trigger went down, in gun state {at['gun_state']}. Rounds: {rounds}.")
    if at["gun_state"] != 7 or not rounds[0] > rounds[1]:
        raise CantTell(f"the gun wasn't firing when N was pressed: state {at['gun_state']}, rounds {rounds}")
    return f"N did nothing in the middle of a held full auto burst, and the gun went on firing: {rounds[0]}, then {rounds[1]} rounds."
