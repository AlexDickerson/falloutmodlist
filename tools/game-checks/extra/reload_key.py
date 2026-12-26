"""Whether one press of R starts a reload every time. On December 25, 2026 it sometimes took Alex several.

The other checks wait until the gun is at rest before they press a key, so none of them would have noticed. This one presses R
at different times after a shot, and says for each miss how long after and in which state the gun was.

python check.py --file extra/reload_key.py ..."""
import contextlib

from checks import Wrong, check, in_mode, m4
from session import CantTell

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


def one_try(game, delay, aimed):
    """Fires a round, presses R once and watches. Returns the gun state just before R, and when the reload began, or None."""
    gun = m4(game)
    game.settle()
    game.carry(gun["ammo"], gun["loaded"] + spares["count"])
    aim = (f"!press SecondaryAttack {delay + 1.5}", "!wait 0.8") if aimed else ()
    states = game.watch(2.5, every=0.1, first=(*aim, "!press PrimaryAttack 0.1", f"!wait {delay}", "!state", "!press ReadyWeapon 0.1"))
    before, after = states[0], states[1:]
    if before["gun"]["loaded"] >= gun["loaded"]:
        raise CantTell("no round was fired, so there was nothing to reload")
    # A reload can also be seen by its rounds, if its state is shorter than the time between two looks.
    began = next((s["time"] for s in after if s["gun_state"] == 4 or s["gun"]["loaded"] > before["gun"]["loaded"]), None)
    game.run("!wait 3")
    return before["gun_state"], began and began - before["time"]


@check("reload-key", fault=nothing_to_load)
def reload_key(game, kit):
    in_hand = m4(game)
    in_mode(game, "semi")
    missed, late, unfired, tries = [], [], 0, 0
    with game.stats("agility"):
        for agility in 1, 10:
            game.set(agility=agility)
            for aimed in False, True:
                for delay in DELAYS:
                    name = f"{delay} s after {'an aimed' if aimed else 'a'} shot at Agility {agility}"
                    try:
                        state, began = one_try(game, delay, aimed)
                    except CantTell as error:
                        if "no round was fired" not in str(error):
                            raise
                        unfired += 1
                        continue
                    tries += 1
                    if began is None:
                        missed.append(f"{name} (gun state {state})")
                    elif began > START:
                        late.append(f"{name} ({began:.1f} s)")
    game.carry(in_hand["ammo"], 600)
    if tries < 12:
        raise CantTell(f"the gun fired in only {tries} of {tries + unfired} tries")
    if missed or late:
        raise Wrong(f"One press of R started no reload in {len(missed)} of {tries} tries: {', '.join(missed) or 'none'}." +
                    (f" It started late in {len(late)}: {', '.join(late)}." if late else ""))
    return f"One press of R started a reload in all {tries} tries, 0.1 to 6 s after a shot, from the hip and aimed, at Agility 1 and 10."
