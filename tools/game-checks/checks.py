"""The checks. Each has the name of the check on Alex's test page that it answers.

A check returns a sentence with what it measured, or raises Wrong with one. `fault` makes the thing it looks at wrong
on purpose, and right again afterwards: a check counts only after it has failed with its fault, see `check.py --prove`.
"""
import contextlib
import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass

from session import OPEN, CantTell, slope

ROOM, ROOM_ID = "DebugRange", "09BD2A"
# Every plugin of ours that the list should have, and the features in them. A missing log means that it didn't load.
OURS = ("AmmoModifiers", "AmmoSwitch", "BlockedShotIcon", "BulletTime", "ConsoleBridge", "CriticalHits", "DamageThreshold", "DerivedStats",
        "EnemyAwareness", "FieldInventory", "GunNoise", "IronManGameplay", "IronManGunplay", "IronManSound", "IronManUI", "IronManVisuals", "ItemCardInfo", "Magazines", "PowerArmorWeapons", "SelectFire", "WeaponStrength")
M4, RIFLE_AMMO = ("ironmanguns.esp", "00F001"), ("Fallout4.esm", "01F278")
MP5, SMG_AMMO = ("ironmanguns.esp", "0EBF99"), ("Munitions - An Ammo Expansion.esl", "000FAF")


class Wrong(Exception):
    """The mod list doesn't do what it should."""


@dataclass
class Check:
    id: str
    run: object
    fault: object
    left: str = ""      # what a person still has to look at, if the check doesn't cover it all
    controls: bool = True       # start it at the clear spot, with no menu open
    fresh: bool = False         # run it before the save is loaded, in the game as it started
    group: str = ""     # checks with the same group stay together, in this order, when several copies share the work
    last: bool = False          # it changes the game so much that it comes after all the others
    again: bool = False         # it may run in a game that other checks were done with, and leaves nothing behind that loading a save doesn't undo. Prove it first, see README.md
    alone: bool = False         # it changes something that all copies share, so no other copy of the same run may play meanwhile
    own_list: bool = False      # it writes to the profile's settings, so it only runs with --list. A run without one leaves it out
    pc: bool = False            # it needs Alex's PC: our panels, window keys, pictures, files of the game's folders. A file of checks
    #                             says it for all of its checks with PC_ONLY = True


CHECKS = []


def check(id, fault=None, left="", **how):
    def add(run):
        CHECKS.append(Check(id, run, fault, left, **how))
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


def wrong_item(item, instead):
    return replaced("form", lambda form: lambda *id: form(*(instead if id == item else id)))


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
@check("util-load", fault=between(["coc QASmoke", "!wait 15"], [f"coc {ROOM}", "!wait 15"]), controls=False, fresh=True)
def loads(game, kit):
    state = game.state()
    room = game.form("Fallout4.esm", ROOM_ID)
    if state["cell"] != room:
        raise Wrong(f"The game started, but not in the test room: it is in cell {state['cell']}.")
    if crashes := game.crashes():
        raise Wrong(f"The game wrote a crash log: {crashes[0]}.")
    return "The game started, and a new game loaded into the test room without a crash."


@check("plugins", fault=replaced("log", lambda log: lambda name: "[1] [2] [E] a made-up error" if name == "SelectFire" else log(name)), controls=False)
def plugins(game, kit):
    problems, no_ui = [], set(game.slots.c.get("ui_mods", ())) & set((game.slots.changes or {}).get("without", ()))
    for name in OURS:
        text = game.log(name)
        if text is None:
            problems.append(f"{name} didn't load")
        else:
            problems += [f"{name}: {line.strip()}" for line in re.findall(r"(?m)^\S+ \S+ \[[WEC]\] (.*)$", text)[:2]
                         if not (no_ui and line.startswith("PrismaUI is missing"))]
    if problems:
        raise Wrong(f"{'; '.join(problems)}.")
    return f"All {len(OURS)} of our own plugins loaded without a warning or an error."


# ---------------------------------------------------------------- health and stats
@check("health-500", fault=stat("health", -50), fresh=True)
def health(game, kit):
    s = game.state()
    near("Health in a new game", s["health"], 500)
    near("Maximum health", s["health_max"], 500)
    return "Health in a new game is 500 of 500."


@check("health-level", again=True, fault=settings(fAVDHealthStartEndMult=5, fHealthEnduranceMult=1, fHealthEnduranceOffset=5))
def health_level(game, kit):
    with game.stats("endurance"):
        game.run("player.setlevel 30")
        game.set(endurance=10)
        found = game.state()["health_max"]
    near("Maximum health at level 30 with Endurance 10", found, 500)
    return "Maximum health is still 500 at level 30 with Endurance 10."


@check("stats-pool", again=True, fault=stat("actionpoints", 20))
def pool(game, kit):
    with game.stats("endurance"):
        for endurance in (5, 10):
            game.set(endurance=endurance)
            near(f"Maximum AP at Endurance {endurance}", game.state()["ap_max"], 50 + 10 * endurance)
    return "Maximum AP is 100 at Endurance 5 and 150 at Endurance 10."


@check("stats-carry", again=True, fault=stat("carryweight", 25))
def carry(game, kit):
    with game.stats("strength", "endurance"):
        for strength, endurance in ((5, 5), (6, 5), (5, 6)):
            game.set(strength=strength, endurance=endurance)
            near(f"Carry weight at Strength {strength} and Endurance {endurance}", game.state()["carry_weight"], 100 + 30 * strength)
    return "Carry weight is 250 with 5 in both, 280 with one more Strength. Endurance doesn't change it."


def slower(set):
    """Leaves Agility at 5 in the game when it should be 10. The game has no name for the refill rate that the console takes."""
    return lambda **stats: set(**{n: 5 if (n, v) == ("agility", 10) else v for n, v in stats.items()})


@contextlib.contextmanager
def nobody_near(game):
    """The people of the test room fight the player at the first shot. In a fight, action points come back at 75% of the
    normal rate, and magazines aren't filled up."""
    people = [a["id"] for a in game.actors() if not a["dead"]]
    game.run(*(f"{p}.disable" for p in people), "player.stopcombat", "!wait 6")
    try:
        yield
    finally:
        if people:
            game.run(*(f"{p}.enable" for p in people), "!wait 1")


@check("stats-refill", again=True, fault=replaced("set", slower))
def refill(game, kit):
    found = {}
    with nobody_near(game), game.stats("agility", "endurance"):
        for agility in (1, 10):
            game.set(endurance=5, agility=agility)
            near(f"Maximum AP at Agility {agility}", game.state()["ap_max"], 100)
            found[agility] = slope(game.watch(6, first=("player.damageav actionpoints 90",)), "ap", rising=True)
            near(f"AP refill per second at Agility {agility}", found[agility], 1 + agility, 0.15 * (1 + agility))
    return f"AP refills {found[1]:.1f} per second at Agility 1 and {found[10]:.1f} at 10 (2 and 11 expected). The maximum stays 100."


@check("stats-sprint", again=True, fault=settings(fSprintActionPointsDrainMult=5))
def sprint(game, kit):
    with game.stats("endurance"):
        game.set(endurance=5)
        game.ready(OPEN)
        game.run("player.resethealth", "!wait 12")
        found = -slope(game.watch(3, first=("!press Forward+Sprint 3",)), "ap", rising=False)
    near("AP used per second of sprinting", found, 10, 1.5)
    return f"Sprinting uses {found:.1f} AP per second, so 100 AP last {100 / found:.0f} seconds."


@contextlib.contextmanager
def changed_by_loading(game, kit):
    added = []

    def lie(reload):
        def then_add():
            reload()
            game.run("player.modav actionpoints 20", "!wait 0.5")
            added.append(20)
        return then_add
    with replaced("reload", lie)(game, kit):
        yield
    for amount in added:
        game.run(f"player.modav actionpoints {-amount}", "!wait 0.5")


@check("stats-save", again=True, fault=changed_by_loading)
def save(game, kit):
    with game.stats("strength", "endurance"):
        game.set(strength=8, endurance=7)
        for when in ("before saving", "after loading"):
            s = game.state()
            near(f"Maximum AP at Endurance 7 {when}", s["ap_max"], 120)
            near(f"Carry weight at Strength 8 {when}", s["carry_weight"], 340)
            if when == "before saving":
                game.reload()
    return "Maximum AP is 120 and carry weight 340 at Endurance 7 and Strength 8, before saving and after loading."


# ---------------------------------------------------------------- the test kit
BUTTON = "IronManTestKit.esp", "000801"


def counts(game, kit):
    return {(e["plugin"], e["id"]): int(game.number(f"player.getitemcount {game.form(e['plugin'], e['id'])}")) for e in kit}


@check("test-kit", fault=not_in_kit, group="kit", last=True)
def test_kit(game, kit):
    if not kit:
        raise CantTell("this round has no kit")
    game.run(f"{game.form(*BUTTON)}.activate player", "!wait 6")
    have = counts(game, kit)
    missing = [e["label"] for e in kit if have[e["plugin"], e["id"]] < e.get("count", 1)]
    if missing:
        raise Wrong(f"The button didn't give {len(missing)} of {len(kit)} items: {', '.join(missing[:5])}.")
    return f"The button gives all {len(kit)} items of this round in the right number."


@check("test-kit-again", fault=wrong_item(BUTTON, ("Fallout4.esm", "000014")), group="kit", last=True)
def test_kit_again(game, kit):
    if not kit:
        raise CantTell("this round has no kit")
    # Ammo, because a new gun brings rounds of its own. First exactly what the kit holds, without the rounds its guns brought.
    used = next((e for e in kit if e.get("count", 1) >= 100), None)
    if not used:
        raise CantTell("this round's kit has no ammo to use up")
    item = game.form(used["plugin"], used["id"])
    game.carry(item, used["count"])
    before = counts(game, kit)
    game.run(f"player.removeitem {item} 50", "!wait 0.5", f"{game.form(*BUTTON)}.activate player", "!wait 6")
    after = counts(game, kit)
    if changed := [e["label"] for e in kit if after[e["plugin"], e["id"]] != before[e["plugin"], e["id"]]]:
        raise Wrong(f"After using up 50 {used['label']}, a second press left a wrong number of: {', '.join(changed[:5])}.")
    room = game.state()["carry_weight"]
    if room < 5000:
        raise Wrong(f"Carry weight is only {room:g} with the kit.")
    return f"A second press replaces only what was used up. Carry weight is {room:g} with the kit."


# ---------------------------------------------------------------- fire modes and magazines
MODES = {"semi": "Semi-auto", "burst": "3-round burst", "full auto": "Full auto"}     # as Select Fire logs them


def modes_said(game):
    """The modes that Select Fire says the gun in hand went to, the last one at the end."""
    gun = game.state()["gun"]["id"]
    return [m.strip() for m in re.findall(rf"weapon {gun} is now in (.+)", game.log("SelectFire") or "")]


def in_mode(game, mode):
    """Presses the real key until Select Fire says that the gun in hand is in this mode."""
    for _ in range(4):
        said = modes_said(game)
        if said and said[-1] == MODES[mode]:
            return
        game.settle()
        game.run("!press 78", "!wait 1")
    raise Wrong(f"N never switched the gun to {mode}. Select Fire last said: {said[-1] if said else 'nothing'}.")


def m4(game, rounds=600):
    return game.hold(game.form(*M4), game.form(*RIFLE_AMMO), rounds)


def mp5(game):
    """It has all three modes."""
    return game.hold(game.form(*MP5), game.form(*SMG_AMMO), 600)


def has_modes(game, name, *modes):
    before = len(modes_said(game))
    for _ in range(4):
        game.settle()
        game.run("!press 78", "!wait 1")
    seen = set(modes_said(game)[before:])
    if seen != {MODES[m] for m in modes}:
        raise Wrong(f"N switches the {name} between {', '.join(sorted(seen)) or 'nothing'}. It should be {', '.join(modes)}.")
    return f"N switches the {name} between {', '.join(modes)}, and nothing else."


@check("recv-mp5", again=True, fault=wrong_mode("burst", "A mode it doesn't have"))
def modes_mp5(game, kit):
    mp5(game)
    return has_modes(game, "MP5", "semi", "burst", "full auto")


@check("recv-m4", again=True, fault=wrong_mode("full auto", "3-round burst"))
def modes_m4(game, kit):
    m4(game)
    return has_modes(game, "M4A1", "semi", "full auto")        # what tools/attachment-pass/guns-modes.tsv gives it, whatever receiver is on it


@check("burst-switch", again=True, fault=wrong_mode("burst", "A mode it doesn't have"),
       left="Look at the lever: in burst it points at three bullets with a line under them.")
def switch(game, kit):
    mp5(game)
    for mode in ("semi", "burst", "full auto"):
        in_mode(game, mode)
    return "N switches the MP5 to semi, burst and full auto."


@check("burst-three", again=True, fault=wrong_mode("burst", "Full auto"))
def three(game, kit):
    mp5(game)
    in_mode(game, "burst")
    tap, held = game.shots(0.1), game.shots(1.5)
    if (tap, held) != (3, 3):
        raise Wrong(f"In burst, a tap fired {tap} rounds and holding the trigger fired {held}. Both should be 3.")
    return "With the MP5 in burst, a tap fires 3 rounds, and so does holding the trigger for 1.5 seconds."


@check("burst-low", again=True, fault=wrong_mode("burst", "Full auto"))
def low(game, kit):
    gun = mp5(game)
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
    game.run("!press PrimaryAttack 0.1", "!wait 2")
    game.settle()
    used = carried - game.state()["gun"]["carried"]
    # An empty gun doesn't reload by itself, whatever the fire mode.
    game.run("!press ReadyWeapon", "!wait 6")
    after = game.state()["gun"]
    if used != 2 or after["carried"] != carried - 2 or after["loaded"] != gun["capacity"]:
        raise Wrong(f"With 2 rounds left, a burst used {used}, and after R the gun held {after['loaded']} of {gun['capacity']}.")
    return "With 2 rounds left, a burst of the MP5 fires 2, and R then reloads the gun to full."


@check("burst-others", again=True, fault=wrong_mode("semi", "Full auto"), left="Semi and full auto in VATS.")
def others(game, kit):
    mp5(game)
    in_mode(game, "semi")
    single = game.shots(1)
    in_mode(game, "full auto")
    auto = game.shots(1)
    if single != 1 or auto < 5:
        raise Wrong(f"Holding the trigger for a second fired {single} in semi (1 expected) and {auto} in full auto (many expected).")
    return f"Holding the trigger for a second fires 1 round in semi and {auto} in full auto."


@check("few-magazines", again=True, fault=replaced("carry", lambda carry: lambda item, count: carry(item, count + 90)))
def magazines(game, kit):
    game.run(f"player.unequipitem {game.form(*M4)}", "!wait 2")      # it logs a gun when it is taken in hand
    gun = m4(game, 45)      # one spare magazine, which even a player without a rig may carry
    game.run("!wait 1")
    said = re.findall(r"in hand: .*?(\d+) carried, (\d+) magazines shown", game.log("Magazines") or "")
    if not said:
        raise CantTell("Magazines logged no count")
    carried, shown = map(int, said[-1])
    wanted = -(-(45 - gun["capacity"]) // gun["capacity"])
    if (carried, shown) != (45, wanted):
        raise Wrong(f"With 45 rounds, the counter works with {carried} rounds and shows {shown} spare magazines instead of {wanted}.")
    return f"With 45 rounds and {gun['capacity']} in the gun, the counter shows {shown} spare magazine(s)."


# ---------------------------------------------------------------- damage
GHOUL, KNIGHT = "000B7E", "000B78"       # in the range, GearTest.esp
SHOOTER = "Fallout4.esm", "0758AF"      # EncRaider02
SHOTGUN, SHELLS = ("IronManGuns.esp", "010015"), ("Fallout4.esm", "01F673")
G3, BIG_AMMO = ("ironmanguns.esp", "0E3F99"), ("Fallout4.esm", "01F66B")
JUMPSUIT = "Fallout4.esm", "01EED7"      # clothes, no armor
MEDIUM, HEAVY = ("IronManOutfits.esp", "000944"), ("IronManOutfits.esp", "000826")


def damage_taken(game, gun, ammo, armor=None, wanted=6, seconds=60):
    """What one shot at the player's body does, by letting an enemy with this gun fire at them. The player gets a lot of
    health for it, because in god mode the log says 0. The room's own actors are away for so long: the enemy would soon
    fight them instead. For a shotgun it is what a blast does if every pellet hits the body."""
    game.run("player.unequipall", *([f"player.additem {game.form(*armor)} 1", f"player.equipitem {game.form(*armor)}"] if armor else []), "!wait 1")
    before = [a["id"] for a in game.actors()]
    new = []
    try:
        game.run(*(f"{a}.disable" for a in before), "player.modav health 20000", f"player.placeatme {game.form(*SHOOTER)} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in before]
        if not new:
            raise CantTell("no enemy appeared")
        enemy, old, weapon = new[0], len(game.hits()), game.form(*gun)
        arm = f"{enemy}.removeallitems", f"{enemy}.additem {weapon} 1", f"{enemy}.additem {game.form(*ammo)} 500", f"{enemy}.equipitem {weapon}"
        # Without its factions it leaves the range's own Gunners and Raiders alone.
        game.run(f"{enemy}.removefromallfactions", f"{enemy}.stopcombat", f"{enemy}.setav aggression 0", f"{enemy}.setav confidence 4",
                 *arm, f"{enemy}.setav health 5000", f"{enemy}.startcombat player")
        shots = {}
        for _ in range(int(seconds / 3)):
            game.run("!wait 3")
            shots = {}
            for h in game.hits()[old:]:
                if "ref 00000014" in h["target"] and weapon in h["weapon"] and h["source"] == "gun" and h["part"] == "torso":
                    shots.setdefault((h["hit"], h["time"]), []).append(float(h["damage"]))
            if len(shots) >= wanted:
                return max(0.01, statistics.median(statistics.mean(s) for s in shots.values())), len(shots)
            latest = [h for h in game.hits()[old:] if enemy in h["attacker"] and h["source"] == "gun"][-1:]
            if latest and weapon not in latest[0]["weapon"]:
                game.run(*arm)      # it picks up guns that lie in the range
        did = Counter(f"{h['weapon']} {h['part']}" for h in game.hits()[old:] if enemy in h["attacker"])
        where = next((f"{a['distance']} away, {'' if a['combat'] else 'not '}in combat" for a in game.actors() if a["id"] == enemy), "gone")
        raise CantTell(f"the enemy hit the player's body only {len(shots)} times in {seconds} seconds. It is {where}. Its hits: {dict(did) or 'none'}")
    finally:
        game.run(*(f"{e}.disable" for e in new), "player.modav health -20000", "player.resethealth", *(f"{a}.enable" for a in before), "!wait 2")


def survives(id, armor, hits, slack, words):
    @check(id, fault=wrong_item(armor, JUMPSUIT) if armor else stat("damageresist", 60))
    def run(game, kit):
        damage, shots = damage_taken(game, M4, RIFLE_AMMO, armor)
        dead = math.ceil(500 / damage)
        if abs(dead - hits) > slack:
            raise Wrong(f"{words}, a 5.56 hit to the body does {damage:.1f} (median of {shots}), so you would die on hit {dead} instead of {hits}.")
        return f"{words}, a 5.56 hit to the body does {damage:.1f} (median of {shots}), so you die on hit {dead} with 500 health."


survives("health-bare", None, 8, 0, "Without armor")
survives("health-medium", MEDIUM, 15, 1, "In medium armor")
survives("health-heavy", HEAVY, 34, 2, "In heavy armor")


def up_close(game, target, away=210):
    """Puts the player in front of a target in the range, three meters away."""
    ref = game.form("GearTest.esp", target)
    alive = lambda: next((a for a in game.actors() if a["id"] == ref and a["loaded"] and not a["dead"]), None)
    if not alive():
        game.run("!wait 22")        # it comes back 20 seconds after it died, to its own place
    for _ in range(5):      # it is alive a little before it is back in its place
        game.run(f"player.moveto {ref}", "!wait 1")
        x, y, z = game.state()["place"]
        game.run(f"player.setpos y {y - away:.0f}", "!wait 1.5")
        there = alive()
        if there and abs(there["distance"] - away) <= 40:
            return ref
        game.run("!wait 3")
    raise CantTell(f"the target isn't {away} away: {there}")


@check("sg-bare", again=True, fault=settings(fDamageWeaponMult=0.3))
def shotgun_bare(game, kit):
    game.hold(game.form(*SHOTGUN), game.form(*SHELLS), 100)
    ghoul = up_close(game, GHOUL, 100)      # so close that hardly a pellet goes past
    health = next(a["health"] for a in game.actors() if a["id"] == ghoul)
    hits, dead = game.shoot(ghoul, 1, "Pelvis")
    body = [h for h in hits if h["part"] != "head"]     # five times the damage there, so a few pellets in the head kill too
    if len(body) < 3:
        raise CantTell(f"only {len(body)} pellets hit the ghoul's body")
    full = statistics.median(float(h["damage"]) for h in body)
    said = f"A full blast from the Remington 870 to the body does {full:.0f}, and a feral ghoul has {health:.0f} health. {len(hits)} pellets hit, {len(hits) - len(body)} of them the head"
    if full < health:
        raise Wrong(f"{said}. It should kill in one.")
    if not dead:
        enough = len(body) / int(body[0]["pellets"]) * full >= health
        raise (Wrong if enough else CantTell)(f"{said}, and the ghoul lived.")
    return f"{said}, and the ghoul died."


@check("tiers-knight-2", again=True, fault=replaced("shoot", lambda shoot: lambda target, most: shoot(target, 5)), left="Whether two .50 hits kill the Knight.")
def knight(game, kit):
    game.hold(game.form(*G3), game.form(*BIG_AMMO), 300)
    hits, dead = game.shoot(up_close(game, KNIGHT), 35)
    body = [float(h["damage"]) for h in hits if h["part"] != "head"]       # power armor is the same all over
    if not body:
        raise CantTell(f"no shot hit the Knight below the head, {game.aimed} degrees off")
    if not dead or not 14 <= len(hits) <= 27:
        raise Wrong(f"The Knight {'died' if dead else 'was still alive'} after {len(hits)} hits with .308, {statistics.median(body):.1f} damage each to the body. It should take about 20.")
    return f"The Knight died after {len(hits)} hits with .308, {statistics.median(body):.1f} damage each to the body."


@check("sg-you", again=True, fault=stat("damageresist", 60))
def shotgun_you(game, kit):
    damage, shots = damage_taken(game, SHOTGUN, SHELLS)
    blasts = math.ceil(500 / damage)
    if not 2 <= blasts <= 5:
        raise Wrong(f"One shotgun blast to the body does {damage:.0f} without armor (median of {shots}), so it takes {blasts} to kill you. About 3 are expected.")
    return f"One shotgun blast to the body does {damage:.0f} without armor (median of {shots}), so it takes {blasts} to kill you with 500 health."
