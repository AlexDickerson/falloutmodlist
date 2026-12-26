"""Whether one press of R starts a reload every time. On December 25, 2026 it sometimes took Alex several.

The other checks wait until the gun is at rest before they press a key, so none of them would have noticed. These press R
at different times after a shot, and say for each miss how long after and in which state the gun was.

python check.py --file extra/reload_key.py ..."""
import contextlib

from checks import M4, MP5, RIFLE_AMMO, SMG_AMMO, Wrong, check, in_mode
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


def one_try(game, gun, ammo, delay, aimed, empty):
    """Fires, presses R once and watches. Returns the gun state just before R, and when the reload began, or None."""
    held = game.hold(gun, ammo, 300)
    game.settle()
    game.carry(ammo, held["loaded"] + spares["count"])
    trigger = 5 if empty else 0.1
    aim = (f"!press SecondaryAttack {delay + 1.5}", "!wait 0.8") if aimed else ()
    states = game.watch(2.5, every=0.1, first=(*aim, f"!press PrimaryAttack {trigger}", f"!wait {trigger + delay}", "!state", "!press ReadyWeapon 0.1"))
    before, after = states[0], states[1:]
    fired = before["gun"]["loaded"] == 0 if empty else 0 < before["gun"]["loaded"] < held["loaded"]
    # A reload can also be seen by its rounds, if its state is shorter than the time between two looks.
    began = next((s["time"] for s in after if s["gun_state"] == 4 or s["gun"]["loaded"] > before["gun"]["loaded"]), None)
    game.run("!wait 3")
    return fired, before["gun_state"], began and began - before["time"]


def presses(id, name, gun, ammo, mode):
    @check(id, fault=nothing_to_load)
    def run(game, kit):
        form, rounds = game.form(*gun), game.form(*ammo)
        game.hold(form, rounds, 300)
        plan = [(1, False, False, d) for d in DELAYS] + [(1, True, False, d) for d in DELAYS] + [(10, False, False, d) for d in DELAYS] + [(10, True, False, d) for d in DELAYS]
        if mode:        # it empties its magazine with the trigger held
            plan += [(5, False, True, d) for d in DELAYS]
        missed, late, tries, now = [], [], 0, None
        with game.stats("agility"):
            for agility, aimed, empty, delay in plan:
                game.set(agility=agility)
                if mode and now != (wanted := mode if empty else "semi"):
                    in_mode(game, wanted)
                    now = wanted
                fired, state, began = one_try(game, form, rounds, delay, aimed, empty)
                if not fired:
                    continue        # there was nothing to reload, or not what this try is about
                tries += 1
                words = f"{delay} s after {'the last round' if empty else 'an aimed shot' if aimed else 'a shot'} at Agility {agility}"
                if began is None:
                    missed.append(f"{words} (gun state {state})")
                elif began > START:
                    late.append(f"{words} ({began:.1f} s)")
        game.carry(rounds, 300)
        if tries < len(plan) / 2:
            raise CantTell(f"the {name} fired as it should in only {tries} of {len(plan)} tries")
        if missed or late:
            raise Wrong(f"{name}: one press of R started no reload in {len(missed)} of {tries} tries: {', '.join(missed) or 'none'}." +
                        (f" It started late in {len(late)}: {', '.join(late)}." if late else ""))
        return f"{name}: one press of R started a reload in all {tries} tries, 0.1 to 6 s after a shot, from the hip and aimed, at Agility 1 and 10."


presses("reload-key-m4", "M4A1", M4, RIFLE_AMMO, "full auto")
presses("reload-key-mp5", "HK MP5", MP5, SMG_AMMO, "full auto")
presses("reload-key-laser", "Laser gun", LASER, CELLS, None)
