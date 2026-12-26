"""Sights that hold still with every gun (Weapon Strength 0.4.0 or newer). It follows the gun's place while aiming. Pictures
don't work for this: clouds, rain and walls change them more than the M16A2's sway. The fault turns the setting off, and then
the M16A2 and the Staccato have to move.

python check.py --file extra/still_sights.py ..."""
import contextlib
import json
import math
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import Wrong, check                     # noqa: E402
from parts_and_reloads import in_hand, only_one     # noqa: E402
from session import CantTell                        # noqa: E402

GUNS = {"M4A1": ("mwiim4.esp", "000001"), "M16A2": ("wzxm4.esp", "0001FE"), "Staccato": ("mwiimike2011.esp", "000F9B")}
STILL = 0.015   # game units (1.43 cm). Measured: held guns up to 0.0034; moving ones 0.10 (M16A2), 0.42 (Staccato), 0.036 (BAR in power armor)
SECONDS = 3.5   # the M16A2's animation takes 3.1


def apply(game, on):
    game.run(f'cgf "MCM.SetModSettingBool" "WeaponStrength" "bSteady:Sights" {int(on)}', "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")
    wanted = "held still" if on else "moved by each gun's own animation"
    if not (said := [line for line in (game.log("WeaponStrength") or "").splitlines() if "sights: " in line and "sway of every gun" in line]):
        raise CantTell("Weapon Strength logged nothing about sights, so it is older than 0.4.0")
    if wanted not in said[-1]:
        raise CantTell(f"the setting didn't change: {said[-1]}")


@contextlib.contextmanager
def moving(game, kit):
    apply(game, False)
    try:
        yield
    finally:
        apply(game, True)


def sway(places):
    """The largest distance of the gun from a steady slide. The whole view slides slowly and evenly with every gun, about 0.2 units in 3.5 seconds."""
    middle = (len(places) - 1) / 2
    times = [n - middle for n in range(len(places))]
    off = [0.0] * len(places)
    for axis in zip(*places):
        mean = sum(axis) / len(axis)
        slope = sum(t * v for t, v in zip(times, axis)) / sum(t * t for t in times)
        off = [o + (v - mean - slope * t) ** 2 for o, t, v in zip(off, times, axis)]
    return math.sqrt(max(off))


def movement(game, name):
    """How far the gun sways while aiming, in game units."""
    form = game.form(*GUNS[name])
    for _ in range(8):      # each new one has other attachments
        only_one(game, form)
        game.hold(form, in_hand(game, form)["ammo"], 100)
        game.view("First")
        game.settle()
        game.run(f"!press SecondaryAttack {SECONDS + 6}", "!wait 2.5")
        state = game.state()
        if state["gun_state"] == 6 and "ScopeMenu" not in state["menus"]:
            break
        game.run("!wait 8")     # a scope that fills the screen has a sway of the game's own
    else:
        raise CantTell(f"the {name} never aimed without a scope that fills the screen")
    states = [json.loads(o) for o in game.run(*["!state", "!wait 0.1"] * round(SECONDS / 0.1)) if o.lstrip().startswith("{")]
    if any(s["gun_state"] != 6 for s in states):
        raise CantTell(f"the {name} was lowered while it was watched")
    places = [s["gun"]["place"] for s in states if s["gun"]["place"]]
    if len(places) < 20:
        raise CantTell(f"only {len(places)} places of the {name} in {SECONDS} seconds")
    game.run("!wait 5")
    return sway(places)


@check("still-sights", fault=moving, alone=True)
def still(game, kit):
    with game.stats("strength"):
        game.set(strength=10)
        found = {name: movement(game, name) for name in GUNS}
    text = ", ".join(f"{name} {moved:.4f}" for name, moved in found.items())
    if found["M4A1"] >= STILL:      # it holds one pose by itself, so something else moves the gun
        raise CantTell(f"even the M4A1 moves: {text}")
    if wrong := [name for name, moved in found.items() if moved >= STILL]:
        raise Wrong(f"The sights of {' and '.join(wrong)} move while aiming. Sway of the gun: {text} units, still is below {STILL}.")
    return f"The sights hold still while aiming. Sway of the gun: {text} units, still is below {STILL}."
