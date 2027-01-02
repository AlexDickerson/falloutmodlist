"""Hits with several damage types, against the armor rule of Damage Threshold. With a plasma barrel the MIER does 45 energy, and
45 physical that sits in its list of damage types. Each has to meet the armor once.

python check.py --file extra/damage_types.py ...

It has no made-up faults. Damage Threshold 0.2.0 fails damage-mixed, so a run without the newer DLL shows that the check notices."""
import contextlib
import re

from checks import HEAVY, M4, MEDIUM, RIFLE_AMMO, SHOOTER, Wrong, check
from pictures import fit
from session import OPEN, CantTell

MIER, CELLS = ("IronManGuns.esp", "11CF99"), ("Fallout4.esm", "0C1897")
PLASMA_BARREL = "IronManGuns.esp", "11C877"      # the default laser barrel takes the physical damage away
LOG = "DamageThreshold-hits.tsv"
STEP = "hit kind raw resistance used armor natural damage_mult threshold_mult reduction game_share rule_share per_second pellets".split()


def lines(game):
    file = game.log_file(LOG)
    return game.text(file).splitlines() if file else []


def hits(game, old, target):
    """The armor lines about this target, each with its steps by kind of damage. A hit's steps come right after it."""
    found, last = [], None
    for line in lines(game)[old:]:
        c = line.split("\t")
        if c[0] == "armor":
            hit = dict(zip(game.HIT, c[1:]))
            last = {**hit, "steps": {}} if hit["target"].endswith(target) else None
            if last:
                found.append(last)
        elif c[0] == "step" and last and c[1] == last["hit"]:
            step = dict(zip(STEP, c[1:]))
            last["steps"][step["kind"]] = {k: float(v) for k, v in step.items() if k not in ("hit", "kind")}
    return found


@contextlib.contextmanager
def target(game, outfit, away=170):
    """Someone who stands still in this outfit, facing the player."""
    game.ready(OPEN)
    before = [a["id"] for a in game.actors()]
    game.run("tcai", *(f"{a}.disable" for a in before), f"player.placeatme {game.form(*SHOOTER)} 1", "!wait 1.5")
    new = [a["id"] for a in game.actors() if a["id"] not in before]
    try:
        if not new:
            raise CantTell("nobody appeared to shoot at")
        who, worn = new[0], game.form(*outfit)
        game.run(f"{who}.setav health 50000", f"{who}.removeallitems", "!wait 0.5", f"{who}.additem {worn} 1", f"{who}.equipitem {worn}", "!wait 2")
        x, y = game.state()["place"][:2]
        game.run(f"{who}.tai", f"{who}.setpos x {x + away}", f"{who}.setpos y {y}", "!wait 1")
        yield who
    finally:
        game.run(*(f"{n}.disable" for n in new), *(f"{a}.enable" for a in before), "tcai", "!wait 1.5")


@check("damage-mixed")
def mixed(game, kit):
    gun = game.form(*MIER)
    game.hold(gun, game.form(*CELLS), 200)
    fit(game, gun, game.form(*PLASMA_BARREL))
    game.hold(gun, game.form(*CELLS), 200)
    with target(game, MEDIUM) as who:
        old = len(lines(game))
        game.shoot(who, 8)
        found = [h for h in hits(game, old, who) if h["source"] == "gun" and "energy" in h["steps"]]
    if len(found) < 3:
        raise CantTell(f"only {len(found)} hits with energy damage were logged")
    armored = 0
    for h in found:
        energy, physical = h["steps"]["energy"], h["steps"].get("physical")
        if not physical:
            raise Wrong(f"A hit had no physical part: {h}")
        said = f"energy {energy['raw']:.2f} against {energy['armor'] + energy['natural']:g}, physical {physical['raw']:.2f} against {physical['armor'] + physical['natural']:g}, health damage {h['damage']} on the {h['part']}"
        if abs(energy["raw"] - physical["raw"]) > 0.05:
            raise Wrong(f"Both kinds do 45, but one met the armor with less than the other: {said}.")
        wanted = {k: max(s["raw"] - s["armor"] - s["natural"], 0.05 * s["raw"]) for k, s in (("energy", energy), ("physical", physical))}
        if abs(sum(wanted.values()) - float(h["damage"])) > 0.1 or abs(wanted["physical"] - float(h["physical"])) > 0.1:
            raise Wrong(f"The hit should do {sum(wanted.values()):.2f}, {wanted['physical']:.2f} of it physical: {said}, {h['physical']} physical.")
        armored += physical["armor"] > 0
    if not armored:
        raise CantTell("no shot met any armor")
    return f"{len(found)} hits by the MIER met the armor once for each kind, such as {said}."


@check("damage-change-clothes")
def change_clothes(game, kit):
    """The armor is read on other threads than the one that changes clothes."""
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 300)
    with target(game, HEAVY) as who:
        old, worn = len(lines(game)), game.form(*HEAVY)
        for _ in range(8):
            if game.state()["gun"]["loaded"] < 10:
                game.run("!press ReadyWeapon", "!wait 6")
            game.aim(who)
            game.run(f"!aim {who} Chest", "!press PrimaryAttack 2", *([f"{who}.unequipitem {worn}", "!wait 0.1", f"{who}.equipitem {worn}", "!wait 0.1"] * 6), "!wait 1")
        found = hits(game, old, who)
    armor = sorted({h["steps"]["physical"]["armor"] for h in found if "physical" in h["steps"]})
    if len(found) < 15 or len(armor) < 2:
        raise CantTell(f"{len(found)} hits, with armor {armor}: too few, or none while the clothes were off")
    # What the target has without armor is the same all the time. Armor that nobody could read would count as that.
    natural = sorted({h["steps"]["physical"]["natural"] for h in found if "physical" in h["steps"]})
    unread = len(re.findall("could not read the armor", game.log("DamageThreshold") or ""))
    return f"{len(found)} hits while the target changed clothes, no crash. Armor {armor}, natural resistance {natural}, {'one warning' if unread else 'no warning'} about unreadable armor."


@check("damage-explosion")
def explosion(game, kit):
    """Pulse grenades do their damage through an effect. It has to meet the average of the whole body."""
    said = game.run("help pulsegrenade 4 expl")[0]
    forms = re.findall(r"EXPL: (\S+) \(([0-9A-Fa-f]{8})\)", said)
    if not forms:
        raise CantTell(f"no pulse grenade explosion: {said[:300]}")
    with target(game, HEAVY, 400) as who:
        old = len(lines(game))
        game.run(f"{who}.placeatme {forms[0][1]} 1", "!wait 2")
        found = [c for c in (line.split("\t") for line in lines(game)[old:]) if c[0] == "effect" and c[1].endswith(who)]
    if not found:
        raise CantTell(f"{forms[0]} had no effect that the log shows")
    instant = [c for c in found if c[5] in ("0", "1")]
    if not any(c[-1] == "whole body" for c in instant):
        raise Wrong(f"The explosion's effect didn't meet the whole body: {found}")
    return f"The effect of {forms[0][0]} met the average of the whole body: {[c[3] + ' ' + c[-1] for c in found]}."
