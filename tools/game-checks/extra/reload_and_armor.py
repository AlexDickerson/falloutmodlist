"""Reload speed from Agility and Intelligence, and armor that needs Endurance (Derived Stats, 0.2.0 or newer), with the
numbers it ships with.

python check.py --file extra/reload_and_armor.py ..."""
import contextlib
import statistics

from checks import HEAVY, M4, RIFLE_AMMO, Wrong, check, in_mode, near, replaced
from session import CantTell

LASER = "Fallout4.esm", "09983B"
CELLS = "Fallout4.esm", "0C1897"


def fixed(stat):
    """Leaves the stat at 5 in the game, whatever the check asks for."""
    return replaced("set", lambda set: lambda **stats: set(**{n: 5 if n == stat else v for n, v in stats.items()}))


@contextlib.contextmanager
def nobody_near(game):
    """The people of the test room fight the player at the first shot. In a fight, magazines aren't filled up and AP comes back slower."""
    people = [a["id"] for a in game.actors() if not a["dead"]]
    game.run(*(f"{p}.disable" for p in people), "player.stopcombat", "!wait 6")
    try:
        yield
    finally:
        if people:
            game.run(*(f"{p}.enable" for p in people), "!wait 1")


def reload_time(game, gun, ammo):
    """Seconds that a reload takes with rounds still in the magazine, the middle one of three. In first person each time: the
    game leaves it by itself now and then, and a reload in third person is another animation with another length."""
    found, silent = [], []
    while len(found) < 3:
        full = game.hold(gun, ammo, 300)["loaded"]
        game.view("First")
        game.settle()
        before = game.state()
        game.shots()
        game.settle()
        left = game.state()["gun"]["loaded"]
        if not 0 < left < full:
            silent.append(f"{left} of {full} rounds, gun state {before['gun_state']}, menus {before['menus']}, place {before['place']}")
            if len(silent) == 4:
                raise CantTell(f"the gun didn't fire before a reload in {len(silent)} tries, after {len(found)} good ones: {'; '.join(silent)}")
            game.run("!wait 6")
            continue
        game.view("First")
        states = game.watch(7, every=0.1, first=("!press ReadyWeapon",))
        busy = [s["time"] for s in states if s["gun_state"] == 4]
        if len(busy) < 3:
            raise CantTell("no reload was seen")
        found.append(busy[-1] - busy[0])
        game.run("!wait 4")
    return statistics.median(found)


def follows(id, name, gun, ammo, stat, other):
    @check(id, fault=fixed(stat), left="Watch a reload at 1 and at 10 once: do the hands and the sound still fit?")
    def run(game, kit):
        form, rounds = game.form(*gun), game.form(*ammo)
        with nobody_near(game), game.stats(stat, other):
            game.set(**{stat: 5, other: 5})
            game.hold(form, rounds, 300)
            if gun == M4:
                in_mode(game, "semi")
            times = {}
            for value in (1, 5, 10):
                game.set(**{stat: value})
                times[value] = reload_time(game, form, rounds)
            game.set(**{stat: 5, other: 10})
            wrong_stat = reload_time(game, form, rounds)
        said = ", ".join(f"{t:.1f} s at {v}" for v, t in times.items())
        for value, speed in ((1, 0.8), (10, 1.25)):
            near(f"The {name} reloads in {said}. Its speed at {stat.title()} {value}, compared with 5,", times[5] / times[value], speed, 0.1)
        if abs(wrong_stat / times[5] - 1) > 0.08:
            raise Wrong(f"The {name} reloads in {wrong_stat:.1f} s with {other.title()} at 10, and in {times[5]:.1f} s with it at 5. It shouldn't matter.")
        return f"With {stat.title()}, the {name} reloads in {said}. {other.title()} makes no difference."


follows("reload-agility", "M4A1", M4, RIFLE_AMMO, "agility", "intelligence")
follows("reload-intelligence", "laser gun", LASER, CELLS, "intelligence", "agility")


def change(states):
    """AP per second. Unlike slope(), it also counts samples in which nothing happens."""
    first, last = states[0], states[-1]
    return (last["ap"] - first["ap"]) / (last["time"] - first["time"])


@check("armor-endurance", fault=fixed("endurance"))
def too_heavy(game, kit):
    worn = game.form(*HEAVY)
    found = {}
    if not game.number(f"player.getitemcount {worn}"):
        game.run(f"player.additem {worn} 1", "!wait 0.5")
    with nobody_near(game), game.stats("endurance", "agility"):
        try:
            game.set(agility=5, endurance=7)
            game.run(f"player.equipitem {worn}", "!wait 2")
            if not game.number(f"player.getequipped {worn}"):
                raise CantTell("the armor isn't worn")
            # Agility 5 gives 6 AP per second, and each missing point takes 2.
            for endurance, wanted in ((7, 6), (6, 4), (4, 0), (2, -4)):
                game.set(endurance=endurance)
                game.run("player.restoreav actionpoints 1000", "player.damageav actionpoints 45", "!wait 6")      # past the wait before a refill
                game.run("player.restoreav actionpoints 1000", "player.damageav actionpoints 40")
                found[endurance] = change(game.watch(4, first=("!wait 0.5",)))
                near(f"AP per second in heavy armor at Endurance {endurance}", found[endurance], wanted, 0.3)
        finally:
            game.run(f"player.unequipitem {worn}", "!wait 1")
        game.set(endurance=2)
        game.run("player.restoreav actionpoints 1000", "player.damageav actionpoints 40", "!wait 0.5")
        near("AP per second without the armor at Endurance 2", change(game.watch(4)), 6, 0.3)
    return f"In heavy armor, AP changes by {', '.join(f'{v:+.1f} per second at Endurance {e}' for e, v in found.items())}. Without it, Endurance makes no difference."
