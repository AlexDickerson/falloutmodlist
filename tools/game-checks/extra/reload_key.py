"""Whether one press of R starts a reload every time. On December 25, 2026 it sometimes took Alex several.

The other checks wait until the gun is at rest before they press a key, so none of them would have noticed. These press R
at different times after a shot, and say for each miss how long after and in which state the gun was.

R may do nothing if no spare magazine holds more rounds than the one in the gun, but the player has to be told (Alex,
December 26). Magazines 0.5.0 does that and logs "reload refused"; older ones say nothing, which counts as a miss here.

python check.py --file extra/reload_key.py ..."""
import contextlib
import re

from checks import M4, MP5, RIFLE_AMMO, SMG_AMMO, Wrong, check, in_mode, nobody_near
from session import CantTell

LASER, CELLS = ("Fallout4.esm", "09983B"), ("Fallout4.esm", "0C1897")
DELAYS = 0.1, 0.4, 0.8, 1.5, 3, 6       # seconds from the shot to R; the gun stays at the ready for about five
START = 1.0                             # so soon it has to begin
spares = {"count": 200}


@contextlib.contextmanager
def nothing_to_load(game, kit):
    """No round but those in the gun, so R can't do anything."""
    spares["count"] = 0
    try:
        yield
    finally:
        spares["count"] = 200


def spares_filled(game):
    """Waits until five seconds of peace have filled the magazines."""
    game.run("!wait 6")
    said = re.findall(r"tracking starts|peace, magazines", game.log("Magazines") or "")
    if said and said[-1] != "peace, magazines":
        raise CantTell("the magazines weren't filled up after 6 s of peace, so the player may still be in a fight")


def refusals(game):
    return (game.log("Magazines") or "").count("reload refused")


def one_try(game, gun, ammo, delay, aimed, empty):
    """Fires, presses R once and watches. Returns the gun state just before R, and when the reload began, or None."""
    held = game.hold(gun, ammo, 300)
    game.settle()
    game.carry(ammo, held["loaded"] + spares["count"])
    spares_filled(game)
    refused = refusals(game)
    trigger = 5 if empty else 0.1
    aim = (f"!press SecondaryAttack {delay + 1.5}", "!wait 0.8") if aimed else ()
    states = game.watch(2.5, every=0.1, first=(*aim, f"!press PrimaryAttack {trigger}", f"!wait {trigger + delay}", "!state", "!press ReadyWeapon 0.1"))
    before, after = states[0], states[1:]
    if not after or any(not s["gun"] or s["gun"]["id"] != gun for s in states):
        raise CantTell(f"no continuous reading of the same gun at {delay} s")
    fired = before["gun"]["loaded"] == 0 if empty else 0 < before["gun"]["loaded"] < held["loaded"]
    # A reload can also be seen by its rounds, if its state is shorter than the time between two looks.
    began = next((s["time"] for s in after if s["gun_state"] == 4 or s["gun"]["loaded"] > before["gun"]["loaded"]), None)
    game.run("!wait 3")
    if fired and refusals(game) > refused:
        raise Wrong(f"R was refused {delay} s after a shot, although the spare magazines were full.")
    return fired, before["gun_state"], None if began is None else began - before["time"]


def trials(automatic, level):
    if level == "routine":
        # Early hip fire and a delayed aimed shot, at opposite ends of the speed range.
        return [(1, False, False, DELAYS[0]), (10, True, False, DELAYS[-1])]
    plan = [(agility, aimed, False, d) for agility in (1, 10) for aimed in (False, True) for d in DELAYS]
    if automatic:
        plan.extend((5, False, True, d) for d in DELAYS)
    return plan


def presses(id, name, gun, ammo, mode):
    @check(id, fault=nothing_to_load)
    def run(game, kit):
        form, rounds = game.form(*gun), game.form(*ammo)
        game.hold(form, rounds, 300)
        plan = trials(mode, game.check_level)
        incomplete = []
        missed, late, tries, now = [], [], 0, None
        try:
            with nobody_near(game), game.stats("agility"):
                for agility, aimed, empty, delay in plan:
                    game.set(agility=agility)
                    if mode and now != (wanted := mode if empty else "semi"):
                        in_mode(game, wanted)
                        now = wanted
                    fired, state, began = one_try(game, form, rounds, delay, aimed, empty)
                    words = f"{delay} s after {'the last round' if empty else 'an aimed shot' if aimed else 'a shot'} at Agility {agility}"
                    if not fired:
                        incomplete.append(f"{words} (gun state {state})")
                        continue
                    tries += 1
                    if began is None:
                        missed.append(f"{words} (gun state {state})")
                    elif began > START:
                        late.append(f"{words} ({began:.1f} s)")
                    if len(missed) == 6:
                        break       # clear enough, and a fault takes long
            game.carry(rounds, 300)
        except CantTell as error:
            if not (missed or late):
                raise
            incomplete.append(f"measurement interrupted: {error}")
        detail = f"{name}: {tries}/{len(plan)} valid trials."
        if incomplete:
            detail += f" Incomplete: {', '.join(incomplete)}."
        if missed or late:
            raise Wrong(f"{detail} No reload after one press of R: {', '.join(missed) or 'none'}." +
                        (f" Late: {', '.join(late)}." if late else ""))
        if tries != len(plan):
            raise CantTell(detail)
        cases = "hip at Agility 1 and aimed at 10" if len(plan) == 2 else "hip and aimed at Agility 1 and 10"
        if any(empty for _, _, empty, _ in plan):
            cases += ", also empty at 5"
        return (f"{detail} One R started each reload within {START:g} s. "
                f"Delays after firing (s): {', '.join(str(d) for d in dict.fromkeys(t[3] for t in plan))}, {cases}.")


presses("reload-key-m4", "M4A1", M4, RIFLE_AMMO, "full auto")
presses("reload-key-mp5", "HK MP5", MP5, SMG_AMMO, "full auto")
presses("reload-key-laser", "Laser gun", LASER, CELLS, None)


@check("reload-key-again", fault=nothing_to_load)
def again(game, kit):
    """Fire a few, reload, fire one, reload again soon after: then the only spare magazine holds fewer rounds than the gun."""
    gun, ammo = game.form(*MP5), game.form(*SMG_AMMO)
    held = game.hold(gun, ammo, 300)
    in_mode(game, "semi")
    log = len(game.log("Magazines") or "")
    missed, told = [], 0
    with nobody_near(game):
        for delay in 0.5, 2, 4, 7:
            game.hold(gun, ammo, 300)
            game.carry(ammo, held["loaded"] + (held["capacity"] if spares["count"] else 0))
            spares_filled(game)
            for shots, wait in (3, 0.5), (1, delay):
                refused = refusals(game)
                fire = ("!press PrimaryAttack 0.1", "!wait 0.4") * shots
                states = game.watch(2.5, every=0.1, first=(*fire, f"!wait {wait}", "!state", "!press ReadyWeapon 0.1"))
                before, after = states[0], states[1:]
                if before["gun"]["loaded"] >= held["loaded"]:
                    raise CantTell(f"no round was fired: {before['gun']}")
                if not any(s["gun_state"] == 4 or s["gun"]["loaded"] > before["gun"]["loaded"] for s in after):
                    if refusals(game) > refused:
                        told += 1
                        break
                    missed.append(f"{'the first' if shots == 3 else 'the second'} press, {wait} s after the shot, with {before['gun']['loaded']} of {held['capacity']} in the gun and {before['gun']['carried']} rounds in all")
                    break
                game.run("!wait 3")
    game.carry(ammo, 300)
    if missed:
        lines = (game.log("Magazines") or "")[log:].strip().splitlines()[-6:]
        raise Wrong(f"HK MP5 with one spare magazine, fire 3, R, fire 1, R: nothing happened, and nothing was said, at {'; '.join(missed)}. Magazines last said: {' | '.join(lines)}")
    return f"HK MP5 with one spare magazine: fire 3, R, fire 1, R, 0.5 to 7 s after the last shot. Each press reloaded or was refused with a sign ({told} of 8 refused)."
