"""R in the middle of a bash or a throw, after B chose other ammo. Ammo Switch empties the gun before it asks the game for a reload. Where the game
refuses that, the gun should keep its rounds, and not stay empty.

python check.py --file extra/switch_ammo_when_busy.py ..."""
import contextlib
import json

from checks import Wrong, check, in_mode, m4
from session import OPEN, CantTell

AP_AMMO, GRENADE = ("AmmoSwitch.esp", "000802"), ("Fallout4.esm", "0EEBED")
DELAYS = (0.05, 0.15, 0.3, 0.45, 0.6, 0.8)      # from the button to B
after = {"commands": []}


@contextlib.contextmanager
def shot_empty(game, kit):
    """Empties the gun after R."""
    after["commands"] = ["!wait 1", "!press PrimaryAttack 5", "!wait 5"]
    try:
        yield
    finally:
        after["commands"] = []


def switches(game):
    return (game.log("AmmoSwitch") or "").count("now uses ammo")


def pressed(game, hold, each_time=lambda: None):
    """Presses the button for a bash or a throw, and R a moment later, which should load the ammo that B chose before. Returns a line for each time, and those with an empty gun."""
    seen, empty = [], []
    for delay in DELAYS:
        each_time()
        m4(game)
        in_mode(game, "full auto")
        game.settle()
        game.run("!press 66", "!wait 0.3")
        lines = switches(game)
        said = game.run(f"!press Melee {hold}", f"!wait {hold + delay}", "!state", "!press ReadyWeapon", "!wait 0.3", "!state", "!wait 5", *after["commands"], "!state")
        at, soon, end = json.loads(said[2]), json.loads(said[5]), json.loads(said[-1])
        seen.append(f"{delay} s: gun state {at['gun_state']}, then {soon['gun_state']}, {'switched' if switches(game) > lines else 'not switched'}, "
                    f"{at['gun']['loaded']}, {soon['gun']['loaded']}, {end['gun']['loaded']} rounds")
        if end["gun"]["loaded"] == 0:
            empty.append(delay)
        if after["commands"]:
            break       # once is enough for the fault
    return seen, empty


def verdict(what, seen, empty):
    if empty:
        raise Wrong(f"After R during a {what}, the gun stayed empty {len(empty)} of {len(seen)} times. {'; '.join(seen)}.")
    return f"R during a {what} never left the gun empty. {'; '.join(seen)}."


@check("ammo-while-bashing", fault=shot_empty)
def bash(game, kit):
    game.carry(game.form(*AP_AMMO), 200)
    refused = lambda: (game.log("AmmoSwitch") or "").count("keeps its ammo")
    before = refused()
    said = verdict("bash", *pressed(game, 0.1))
    if refused() == before:
        raise CantTell(f"the game never refused a reload, so R never came in the middle of a bash. {said}")
    return said


@check("ammo-while-throwing", fault=shot_empty)
def throw(game, kit):
    game.carry(game.form(*AP_AMMO), 200)
    grenade = game.form(*GRENADE)
    game.ready(OPEN)
    game.run(f"player.additem {grenade} 20", "!wait 0.5", f"player.equipitem {grenade}", "!wait 1.5")
    had = game.number(f"player.getitemcount {grenade}")
    seen, empty = pressed(game, 1.0, lambda: (game.run("player.resethealth"), game.ready(OPEN)))
    if (left := game.number(f"player.getitemcount {grenade}")) >= had:
        raise CantTell(f"no grenade was thrown: {had:g} before, {left:g} after")
    return verdict("throw", seen, empty)
