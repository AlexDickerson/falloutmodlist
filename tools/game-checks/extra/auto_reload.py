"""The setting that lets an empty gun reload by itself (Magazines, 0.3.0 or newer). It is changed the way the settings menu
does it, and applies when the pause menu closes. All copies of the game share the file that MCM keeps it in, so each check
puts the old value back right after its own copy has read the new one.

python check.py --file extra/auto_reload.py ..."""
import contextlib
import json
import re

from checks import SHELLS, SHOTGUN, Wrong, check, in_mode, m4
from session import CantTell

upside_down = {"on": False}     # a fault swaps on and off


def said(game):
    """What Magazines logged each time it read the setting."""
    return re.findall(r"an empty gun (reloads by itself|waits for the reload key)", game.log("Magazines") or "")


def apply(game, on):
    before = len(said(game))
    game.run(f'cgf "MCM.SetModSettingBool" "Magazines" "bAutoReload:Reload" {int(on)}', "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")
    now = said(game)
    if len(now) == before:
        raise Wrong("Magazines didn't read its settings again when the pause menu closed.")
    if (now[-1] == "reloads by itself") != bool(on):
        raise Wrong(f"The setting was changed to {int(on)}, but then Magazines said that an empty gun {now[-1]}.")


@contextlib.contextmanager
def setting(game, on):
    if not said(game):
        raise CantTell("Magazines logged nothing about this setting, so it is older than 0.3.0")
    old = said(game)[-1] == "reloads by itself"
    file = f'cgf "MCM.SetModSettingBool" "Magazines" "bAutoReload:Reload" {int(old)}'
    try:
        apply(game, on != upside_down["on"])
        game.run(file, "!wait 0.5")     # only in the file: this copy keeps what it read
        yield
    finally:
        game.run(file, "!wait 0.5")
        apply(game, old)


@contextlib.contextmanager
def swapped(game, kit):
    upside_down["on"] = True
    try:
        yield
    finally:
        upside_down["on"] = False


def down_to_one(game):
    """Fires until one round is left."""
    for _ in range(60):
        left = game.state()["gun"]["loaded"]
        if left <= 1:
            break
        in_mode(game, "full auto" if left > 8 else "semi")
        game.shots(0.2 if left > 8 else 0.1)
    game.settle()
    if (left := game.state()["gun"]["loaded"]) != 1:
        raise CantTell(f"the gun should have one round left, but has {left}")


def last_round(game, seconds=8):
    """Fires it and watches the gun. Returns the state before, and those after it."""
    before = game.state()
    return before, game.watch(seconds, first=("!press PrimaryAttack 0.1",))


def tell(states):
    return "loaded " + " ".join(str(s["gun"]["loaded"]) for s in states) + ", gun states " + " ".join(str(s["gun_state"]) for s in states)


@check("auto-reload-on", fault=swapped, group="auto-reload", alone=True)
def on(game, kit):
    gun = m4(game)
    with setting(game, True):
        down_to_one(game)
        lines = len(re.findall("0 loaded before", game.log("Magazines")))
        before, after = last_round(game)
    end = after[-1]["gun"]
    if end["loaded"] != gun["capacity"] or end["carried"] != before["gun"]["carried"] - 1:
        raise Wrong(f"With the setting on, the M4A1 holds {end['loaded']} of {gun['capacity']} rounds 8 s after its last shot: {tell(after)}.")
    if len(re.findall("0 loaded before", game.log("Magazines"))) != lines + 1:
        raise Wrong("The gun reloaded by itself, but Magazines didn't count it as a change of magazine.")
    empty = next((s["time"] for s in after if s["gun"]["loaded"] == 0), None)
    start = next((s["time"] for s in after if s["gun_state"] == 4), None)
    when = f"{start - empty:.1f} s after the last shot" if empty and start else "after the last shot"
    return f"With the setting on, the M4A1 starts to reload {when}, takes one spare magazine, and holds {end['loaded']} rounds."


@check("auto-reload-off", fault=swapped, group="auto-reload", alone=True)
def off(game, kit):
    gun = m4(game)
    with setting(game, False):
        down_to_one(game)
        _, after = last_round(game)
        if after[-1]["gun"]["loaded"] or any(s["gun_state"] == 4 for s in after):
            raise Wrong(f"With the setting off, the M4A1 reloaded by itself: {tell(after)}.")
        game.run("!press ReadyWeapon", "!wait 6")
        if (now := game.state()["gun"]["loaded"]) != gun["capacity"]:
            raise Wrong(f"With the setting off, the M4A1 holds {now} rounds after R instead of {gun['capacity']}.")
    return f"With the setting off, the M4A1 stays empty for 8 s, and R then loads {now} rounds."


@check("auto-reload-held", fault=swapped, group="auto-reload", alone=True)
def held(game, kit):
    """The trigger stays down past the last round."""
    m4(game)
    with setting(game, True):
        in_mode(game, "full auto")
        game.settle()
        after = game.watch(10, first=("!press PrimaryAttack 4",))
    counts = [s["gun"]["loaded"] for s in after]
    if 0 not in counts:
        raise CantTell(f"the gun was never seen empty: {tell(after)}")
    if not any(counts[counts.index(0):]):
        raise Wrong(f"The M4A1 didn't reload after its magazine was emptied with the trigger held: {tell(after)}.")
    return f"The M4A1 also reloads by itself when the trigger is held past the last round: {tell(after)}."


@check("auto-reload-shotgun", fault=swapped, group="auto-reload", alone=True)
def shotgun(game, kit):
    """Another gun, with its own way to reload."""
    gun = game.hold(game.form(*SHOTGUN), game.form(*SHELLS), 100)
    with setting(game, True):
        for _ in range(3 * gun["capacity"]):
            if game.state()["gun"]["loaded"] <= 1:
                break
            game.shots(0.1)
        game.settle()
        before, after = last_round(game, 12)
        if before["gun"]["loaded"] != 1:
            raise CantTell(f"the shotgun should have one shell left, but has {before['gun']['loaded']}")
    if after[-1]["gun"]["loaded"] < 2:
        raise Wrong(f"The Riot Shotgun didn't reload by itself: {tell(after)}.")
    return f"The Riot Shotgun reloads by itself too: {tell(after)}."


extra_rounds = {"count": 0}


@contextlib.contextmanager
def more_ammo(game, kit):
    extra_rounds["count"] = 60
    try:
        yield
    finally:
        extra_rounds["count"] = 0


@check("auto-reload-no-ammo", fault=more_ammo, group="auto-reload", alone=True)
def no_ammo(game, kit):
    m4(game)
    with setting(game, True):
        down_to_one(game)
        ammo = game.form("Fallout4.esm", "01F278")
        game.carry(ammo, 1 + extra_rounds["count"])
        _, after = last_round(game)
        game.carry(ammo, 600)
    if any(s["gun"] and (s["gun"]["loaded"] > 1 or s["gun_state"] == 4) for s in after):
        raise Wrong(f"The M4A1 tried to reload with no ammo left: {json.dumps([s['gun_state'] for s in after])}.")
    return "With the setting on and no ammo left, the M4A1 doesn't try to reload."
