"""The checks. Each has the name of the check on Alex's test page that it answers.

A check returns a sentence with what it measured, or raises Wrong with one. `fault` makes the thing it looks at wrong
on purpose, and right again afterwards: a check counts only after it has failed with its fault, see `check.py --prove`.
"""
import contextlib
import re
from dataclasses import dataclass

from session import CantTell, slope

ROOM, ROOM_ID = "DebugRange", "09BD2A"
# Every plugin of ours that the list should have. A missing log means that the plugin didn't load.
OURS = ("AmmoModifiers", "AmmoSwitch", "BlockedShotIcon", "BulletTime", "ConsoleBridge", "CriticalHits", "DamageThreshold", "DerivedStats",
        "EnemyAwareness", "FieldInventory", "GunNoise", "ItemCardInfo", "Magazines", "PowerArmorWeapons", "SelectFire", "WeaponStrength")
M4, RIFLE_AMMO = ("mwiim4.esp", "000001"), ("Fallout4.esm", "01F278")


class Wrong(Exception):
    """The mod list doesn't do what it should."""


@dataclass
class Check:
    id: str
    run: object
    fault: object
    left: str = ""      # what a person still has to look at, if the check doesn't cover it all


CHECKS = []


def check(id, fault=None, left=""):
    def add(run):
        CHECKS.append(Check(id, run, fault, left))
        return run
    return add


def near(what, found, wanted, slack=0.5):
    if abs(found - wanted) > slack:
        raise Wrong(f"{what} is {found:g}, but should be {wanted:g}.")


# ---------------------------------------------------------------- faults
def between(before, after):
    @contextlib.contextmanager
    def fault(game, kit):
        game.run(*before, "!wait 0.5")
        try:
            yield
        finally:
            game.run(*after, "!wait 0.5")
    return fault


def stat(name, amount):
    return between([f"player.modav {name} {amount}"], [f"player.modav {name} {-amount}"])


def settings(**values):
    @contextlib.contextmanager
    def fault(game, kit):
        old = {name: game.number(f"getgs {name}") for name in values}
        with between([f"setgs {n} {v}" for n, v in values.items()], [f"setgs {n} {v:g}" for n, v in old.items()])(game, kit):
            yield
    return fault


def replaced(name, make):
    """Swaps a method of the game for one that lies."""
    @contextlib.contextmanager
    def fault(game, kit):
        setattr(game, name, make(getattr(game, name)))
        try:
            yield
        finally:
            delattr(game, name)
    return fault


def wrong_mode(mode, instead):
    @contextlib.contextmanager
    def fault(game, kit):
        right = MODES[mode]
        MODES[mode] = instead
        try:
            yield
        finally:
            MODES[mode] = right
    return fault


@contextlib.contextmanager
def not_in_kit(game, kit):
    kit.append({"plugin": "Fallout4.esm", "id": "00000F", "count": 90000, "label": "90,000 caps"})
    try:
        yield
    finally:
        kit.pop()


# ---------------------------------------------------------------- after every install
@check("util-load", fault=between(["coc QASmoke", "!wait 15"], [f"coc {ROOM}", "!wait 15"]))
def loads(game, kit):
    state = game.state()
    room = game.form("Fallout4.esm", ROOM_ID)
    if state["cell"] != room:
        raise Wrong(f"The game started, but not in the test room: it is in cell {state['cell']}.")
    if crashes := game.crashes():
        raise Wrong(f"The game wrote a crash log: {crashes[0]}.")
    return "The game started, and a new game loaded into the test room without a crash."


@check("plugins", fault=replaced("log", lambda log: lambda name: "[1] [2] [E] a made-up error" if name == "SelectFire" else log(name)))
def plugins(game, kit):
    problems = []
    for name in OURS:
        text = game.log(name)
        if text is None:
            problems.append(f"{name} didn't load")
        else:
            problems += [f"{name}: {line.strip()}" for line in re.findall(r"(?m)^\S+ \S+ \[[WEC]\] (.*)$", text)[:2]]
    if problems:
        raise Wrong(f"{'; '.join(problems)}.")
    return f"All {len(OURS)} of our own plugins loaded without a warning or an error."


# ---------------------------------------------------------------- health and stats
@check("health-500", fault=stat("health", -50))
def health(game, kit):
    s = game.state()
    near("Health in a new game", s["health"], 500)
    near("Maximum health", s["health_max"], 500)
    return "Health in a new game is 500 of 500."


@check("health-level", fault=settings(fAVDHealthStartEndMult=5, fHealthEnduranceMult=1, fHealthEnduranceOffset=5))
def health_level(game, kit):
    with game.stats("endurance"):
        game.run("player.setlevel 30")
        game.set(endurance=10)
        found = game.state()["health_max"]
    near("Maximum health at level 30 with Endurance 10", found, 500)
    return "Maximum health is still 500 at level 30 with Endurance 10."


@check("stats-pool", fault=stat("actionpoints", 20))
def pool(game, kit):
    with game.stats("endurance"):
        for endurance in (5, 10):
            game.set(endurance=endurance)
            near(f"Maximum AP at Endurance {endurance}", game.state()["ap_max"], 50 + 10 * endurance)
    return "Maximum AP is 100 at Endurance 5 and 150 at Endurance 10."


@check("stats-carry", fault=stat("carryweight", 25))
def carry(game, kit):
    with game.stats("strength", "endurance"):
        for strength, endurance in ((5, 5), (6, 5), (5, 6)):
            game.set(strength=strength, endurance=endurance)
            near(f"Carry weight at Strength {strength} and Endurance {endurance}", game.state()["carry_weight"], 175 + 10 * strength + 5 * endurance)
    return "Carry weight is 250 with 5 in both, 260 with one more Strength and 255 with one more Endurance."


@check("stats-refill", fault=stat("actionpointsrate", 6))
def refill(game, kit):
    found = {}
    with game.stats("agility", "endurance"):
        for agility in (1, 10):
            game.set(endurance=5, agility=agility)
            near(f"Maximum AP at Agility {agility}", game.state()["ap_max"], 100)
            found[agility] = slope(game.watch(6, first=("player.damageav actionpoints 90",)), "ap", rising=True)
            near(f"AP refill per second at Agility {agility}", found[agility], 1 + agility, 0.15 * (1 + agility))
    return f"AP refills {found[1]:.1f} per second at Agility 1 and {found[10]:.1f} at 10 (2 and 11 expected). The maximum stays 100."


@check("stats-sprint", fault=settings(fSprintActionPointsDrainMult=0.2))
def sprint(game, kit):
    with game.stats("endurance"):
        game.set(endurance=5)
        game.run("player.resethealth", "!wait 12")
        found = -slope(game.watch(3, first=("!press Forward+Sprint 3",)), "ap", rising=False)
    near("AP used per second of sprinting", found, 10, 1.5)
    return f"Sprinting uses {found:.1f} AP per second, so 100 AP last {100 / found:.0f} seconds."


# ---------------------------------------------------------------- the test kit
BUTTON = "IronManTestKit.esp", "000801"


def counts(game, kit):
    return {(e["plugin"], e["id"]): int(game.number(f"player.getitemcount {game.form(e['plugin'], e['id'])}")) for e in kit}


@check("test-kit", fault=not_in_kit)
def test_kit(game, kit):
    if not kit:
        raise CantTell("this round has no kit")
    game.run(f"{game.form(*BUTTON)}.activate player", "!wait 6")
    have = counts(game, kit)
    missing = [e["label"] for e in kit if have[e["plugin"], e["id"]] < e.get("count", 1)]
    if missing:
        raise Wrong(f"The button didn't give {len(missing)} of {len(kit)} items: {', '.join(missing[:5])}.")
    return f"The button gives all {len(kit)} items of this round in the right number."


@check("test-kit-again", fault=replaced("form", lambda form: lambda *id: "00000014" if id == BUTTON else form(*id)))
def test_kit_again(game, kit):
    if not kit:
        raise CantTell("this round has no kit")
    before = counts(game, kit)
    used = kit[0]
    game.run(f"player.removeitem {game.form(used['plugin'], used['id'])} 1", f"{game.form(*BUTTON)}.activate player", "!wait 6")
    after = counts(game, kit)
    if changed := [e["label"] for e in kit if after[e["plugin"], e["id"]] != before[e["plugin"], e["id"]]]:
        raise Wrong(f"After using up one {used['label']}, a second press left a wrong number of: {', '.join(changed[:5])}.")
    room = game.state()["carry_weight"]
    if room < 5000:
        raise Wrong(f"Carry weight is only {room:g} with the kit.")
    return f"A second press replaces only what was used up. Carry weight is {room:g} with the kit."


# ---------------------------------------------------------------- fire modes and magazines
MODES = {"semi": "Semi-auto", "burst": "3-round burst", "full auto": "Full auto"}     # as Select Fire logs them


def in_mode(game, mode):
    """Presses the real key until Select Fire says that it is in this mode."""
    for _ in range(4):
        said = re.findall(r"is now in (.+)", game.log("SelectFire") or "")
        if said and said[-1].strip() == MODES[mode]:
            return
        game.run("!press 78", "!wait 1")
    raise Wrong(f"N never switched the M4A1 to {mode}. Select Fire last said: {said[-1] if said else 'nothing'}.")


def m4(game, rounds=600):
    return game.hold(game.form(*M4), game.form(*RIFLE_AMMO), rounds)


@check("burst-switch", fault=wrong_mode("burst", "A mode it doesn't have"),
       left="Look at the lever: in burst it points at three bullets with a line under them.")
def switch(game, kit):
    m4(game)
    for mode in ("semi", "burst", "full auto"):
        in_mode(game, mode)
    return "N switches the M4A1 to semi, burst and full auto."


@check("burst-three", fault=wrong_mode("burst", "Full auto"))
def three(game, kit):
    m4(game)
    in_mode(game, "burst")
    tap, held = game.shots(0.1), game.shots(1.5)
    if (tap, held) != (3, 3):
        raise Wrong(f"In burst, a tap fired {tap} rounds and holding the trigger fired {held}. Both should be 3.")
    return "In burst, a tap fires 3 rounds, and so does holding the trigger for 1.5 seconds."


@check("burst-low", fault=wrong_mode("burst", "Full auto"))
def low(game, kit):
    gun = m4(game)
    in_mode(game, "semi")
    while (loaded := game.state()["gun"]["loaded"]) % 3 != 2:
        if game.shots() != 1:
            raise CantTell("a single shot didn't take one round")
    in_mode(game, "burst")
    for _ in range(loaded // 3):
        game.shots()
    if (left := game.state()["gun"]["loaded"]) != 2:
        raise Wrong(f"Bursts from {loaded} rounds should leave 2, but left {left}.")
    carried = game.state()["gun"]["carried"]
    game.run("!press PrimaryAttack 0.1", "!wait 6")
    after = game.state()["gun"]
    if after["carried"] != carried - 2 or after["loaded"] != gun["capacity"]:
        raise Wrong(f"With 2 rounds left, a burst used {carried - after['carried']}, and the gun then held {after['loaded']} of {gun['capacity']}.")
    return "With 2 rounds left, a burst fires 2, and the gun then reloads to full."


@check("burst-others", fault=wrong_mode("semi", "Full auto"), left="Semi and full auto in VATS.")
def others(game, kit):
    m4(game)
    in_mode(game, "semi")
    single = game.shots(1)
    in_mode(game, "full auto")
    auto = game.shots(1)
    if single != 1 or auto < 5:
        raise Wrong(f"Holding the trigger for a second fired {single} in semi (1 expected) and {auto} in full auto (many expected).")
    return f"Holding the trigger for a second fires 1 round in semi and {auto} in full auto."


@check("few-magazines", fault=replaced("carry", lambda carry: lambda item, count: carry(item, count + 90)))
def magazines(game, kit):
    game.run(f"player.unequipitem {game.form(*M4)}", "!wait 2")      # it logs a gun when it is taken in hand
    gun = m4(game, 75)
    game.run("!wait 1")
    said = re.findall(r"in hand: .*?(\d+) carried, (\d+) magazines shown", game.log("Magazines") or "")
    if not said:
        raise CantTell("Magazines logged no count")
    carried, shown = map(int, said[-1])
    wanted = -(-(75 - gun["capacity"]) // gun["capacity"])
    if (carried, shown) != (75, wanted):
        raise Wrong(f"With 75 rounds, the counter works with {carried} rounds and shows {shown} magazines instead of {wanted}.")
    return f"With 75 rounds and {gun['capacity']} in the gun, the counter shows {shown} magazines."
