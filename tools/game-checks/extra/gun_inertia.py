"""The gun lags behind the player and comes back (Gun Inertia). It follows the gun's place as seen from the camera while the
player strafes, turns and stands. The fault switches the plugin off, and then the gun must not lag.

python check.py --file extra/gun_inertia.py ..."""
import contextlib
import json
import math
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import M4, RIFLE_AMMO, Wrong, check     # noqa: E402
from session import CantTell                        # noqa: E402

MOVED = 0.15    # game units (1.43 cm)
REST = 0.05


def switch(game, on):
    game.run(f'cgf "MCM.SetModSettingBool" "GunInertia" "bEnabled:General" {int(on)}', "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")
    said = [line for line in (game.log("GunInertia") or "").splitlines() if "inertia: " in line]
    if not said or f"inertia: {'on' if on else 'off'}" not in said[-1]:
        raise CantTell(f"the setting didn't change: {said[-1:] or 'nothing in the log'}")


@contextlib.contextmanager
def off(game, kit):
    switch(game, False)
    try:
        yield
    finally:
        switch(game, True)


def places(game, *commands, seconds=1.2, every=0.05):
    """The gun's places from the camera, after these commands. The game's idle camera would spoil them."""
    states = game.watch(seconds, every, commands)
    if any(s["camera"] not in ("first_person", "iron_sights") or not s["gun"] or not s["gun"]["place"] for s in states):
        raise CantTell("the gun couldn't be followed in first person")
    return [s["gun"]["place"] for s in states]


def mean(points):
    return [sum(axis) / len(axis) for axis in zip(*points)]


def rest(game):
    return mean(places(game, "!wait 2", seconds=1))


@check("gun-inertia", fault=off, alone=True)
def inertia(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.ready()
    game.settle()
    before = rest(game)
    # Left and right cancel out what the walking animation does by itself.
    left = mean(places(game, "!press StrafeLeft 1", "!wait 0.4", seconds=0.5))
    game.ready()
    right = mean(places(game, "!press StrafeRight 1", "!wait 0.4", seconds=0.5))
    game.ready()
    after = rest(game)
    side = left[0] - right[0]
    drift = math.dist(before, after)
    text = f"strafing left and right puts the gun {side:.2f} units apart, and at rest it is {drift:.3f} units from where it was"
    if drift > REST:
        raise Wrong(f"The gun doesn't come back: {text}.")
    if side < MOVED:
        raise Wrong(f"The gun doesn't lag: {text}, should be at least {MOVED}.")
    return f"The gun lags and comes back: {text}."
