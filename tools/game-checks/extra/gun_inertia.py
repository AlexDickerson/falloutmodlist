"""Gun Inertia: the gun lags behind the player and comes back, on foot and in power armor, and shots go to the middle of the
screen wherever the gun points. The lag is the gun's place on the first person body while the player strafes, with the plugin on
and off. It needs Console Bridge 0.6.7. For the shots, a test setting holds the gun 10 degrees to the left.

python check.py --file extra/gun_inertia.py ..."""
import contextlib
import json
import math
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import KNIGHT, M4, RIFLE_AMMO, Wrong, check, up_close      # noqa: E402
from parts_and_reloads import in_hand               # noqa: E402
from power_armor_guns import LMG, in_suit           # noqa: E402
from session import CantTell                        # noqa: E402

MOVED = 0.3     # game units (1.43 cm)
REST = 0.2      # the pose at the hip moves a little by itself
working = True


def change(game, command, wanted):
    game.run(command, "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")
    said = [line for line in (game.log("GunInertia") or "").splitlines() if "inertia: " in line]
    if not said or wanted not in said[-1]:
        raise CantTell(f"the setting didn't change: {said[-1:] or 'nothing in the log'}")


def switch(game, on):
    change(game, f'cgf "MCM.SetModSettingBool" "GunInertia" "bEnabled:General" {int(on)}', f"inertia: {'on' if on else 'off'}")


@contextlib.contextmanager
def held_left(game, degrees):
    set_to = lambda n: change(game, f'cgf "MCM.SetModSettingFloat" "GunInertia" "fHold:Test" {n:.1f}', f"held {n} degrees")
    set_to(degrees)
    try:
        yield
    finally:
        set_to(0)


@contextlib.contextmanager
def off(game, kit):
    """The plugin stays off all the time, so on and off are the same."""
    global working
    working = False
    try:
        yield
    finally:
        working = True


def places(game, *commands, seconds=1.2, every=0.05):
    """The gun's places on the body, after these commands. The game's idle camera would spoil them."""
    states = game.watch(seconds, every, commands)
    if states[0]["gun"] and "on_body" not in states[0]["gun"]:
        raise CantTell("this Console Bridge doesn't say where the gun is on the body, 0.6.7 does")
    if any(s["camera"] not in ("first_person", "iron_sights") or not s["gun"] or not s["gun"]["on_body"] for s in states):
        raise CantTell("the gun couldn't be followed in first person")
    return [s["gun"]["on_body"] for s in states]


def mean(points):
    return [sum(axis) / len(axis) for axis in zip(*points)]


def rest(game):
    return mean(places(game, "!wait 2", seconds=1))


def strafes(game, on):
    """How far apart strafing left and right puts the gun, and where it rests two seconds after."""
    switch(game, on)
    game.run("!press Forward 0.1", "!wait 1.5")     # keeps the idle camera away
    left = mean(places(game, "!press StrafeLeft 1", "!wait 0.4", seconds=0.5))
    game.run("!wait 1.5")
    right = mean(places(game, "!press StrafeRight 1", "!wait 0.4", seconds=0.5))
    return left[0] - right[0], rest(game)


def lag(game):
    """Fails unless the gun in hand lags while the player strafes, and then goes back to where it is without the plugin."""
    try:
        without, still = strafes(game, False)
        with_it, after = strafes(game, working)
    finally:
        switch(game, True)
    more, drift = with_it - without, math.dist(still, after)
    text = f"strafing left and right puts the gun {with_it:.2f} units apart, {without:.2f} without the plugin, and at rest it is {drift:.3f} units from where it is without"
    if drift > REST:
        raise Wrong(f"The gun doesn't come back: {text}.")
    if more < MOVED:
        raise Wrong(f"The gun doesn't lag: {text}. The difference should be at least {MOVED}.")
    return text


@check("gun-inertia", fault=off, alone=True)
def inertia(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.ready()
    game.settle()
    return f"The gun lags and comes back: {lag(game)}."


@check("gun-inertia-power-armor", fault=off, alone=True, last=True)
def armored(game, kit):
    with in_suit(game) as notes:
        gun = game.form(*LMG)
        game.run(f"player.additem {gun} 1", "!wait 0.5", f"player.equipitem {gun}", "!wait 2")
        game.hold(gun, in_hand(game, gun)["ammo"], 200)
        text = lag(game)
    if "PowerArmorFirstRoot" not in (game.log("GunInertia") or ""):
        raise Wrong("Gun Inertia never saw the first person body of power armor.")
    return f"In power armor the MG 34 lags and comes back: {text}.{''.join(notes)}"


AWAY, SHOTS, DEGREES = 400, 8, 10       # that far to the side misses a Knight by a meter
turned = 0


@contextlib.contextmanager
def looks_aside(game, kit):
    """What a gun that aims for itself would do: the view is as far off as the gun."""
    global turned
    turned = DEGREES
    try:
        yield
    finally:
        turned = 0


def aimed_hits(game, aside=0):
    """How many rounds hit the Knight, how many left the gun, and where the gun was. A tap can fire two."""
    knight = up_close(game, KNIGHT, AWAY)
    old, seen, fired = len(game.hits()), [], 0
    for _ in range(SHOTS):
        if game.state()["gun"]["loaded"] == 0:
            game.run("!press ReadyWeapon", "!wait 6")
        game.aim(knight)
        angle = game.heading_to(knight) - aside
        *_, state = game.run(f"!aim {knight} Chest", *([f"player.setangle z {angle:.1f}"] if aside else []), "!press SecondaryAttack 2.5", "!wait 1.2", "!state")
        *_, after = game.run("!press PrimaryAttack 0.1", "!wait 0.8", "!state")
        state, after = json.loads(state), json.loads(after)
        game.run("!wait 1.7")
        if state["gun_state"] != 6:
            raise CantTell(f"the player wasn't aiming, gun state {state['gun_state']}")
        fired += state["gun"]["loaded"] - after["gun"]["loaded"]
        seen.append(state["gun"]["on_body"])
    return len([h for h in game.hits()[old:] if h["target"].endswith(knight)]), fired, mean(seen)


@check("gun-inertia-shots", fault=looks_aside, alone=True)
def shots(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 200)
    straight, first, here = aimed_hits(game)
    with held_left(game, DEGREES):
        held, second, there = aimed_hits(game, turned)
    moved = math.dist(here, there)
    text = f"{straight} of {first} aimed rounds hit a Knight {AWAY} units away, and {held} of {second} with the gun held {DEGREES} degrees to the left, {moved:.1f} units from its place"
    if min(first, second) < SHOTS or straight < first * 0.75:
        raise CantTell(f"too few hits to compare: {text}")
    if moved < 1:
        raise CantTell(f"the gun didn't move to the side: {text}")
    if held < second * 0.75:
        raise Wrong(f"Shots follow the gun instead of the middle of the screen: {text}.")
    return f"Shots go to the middle of the screen: {text}."
