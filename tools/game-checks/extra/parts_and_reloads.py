"""Damage of attachments, shotgun shells and slugs against armor, and reloads with rounds still in the magazine.
Needs Console Bridge 0.4.2, which lists the attachments of the gun in hand. The barrel checks need a newer one that also lists
the damage of the explosion that a round makes.

python check.py --file extra/parts_and_reloads.py ..."""
import contextlib
import math
import statistics
import sys
from pathlib import Path

from checks import G3, HEAVY, JUMPSUIT, M4, MEDIUM, MP5, SHELLS, SHOOTER, SHOTGUN, Wrong, check, replaced, wrong_item
from session import OPEN, CantTell

sys.path.insert(0, str(Path(__file__).parent))
from reload_key import nobody_near, spares_filled        # noqa: E402

WHALEGUN, TINA = ("t6m_whalegun.esp", "000616"), ("t6m_357mag.esp", "00077B")
# Barrels come in families, and a gun takes only one of them.
WHALEGUN_BARRELS = [["0004B5", "0004B6", "0004B7", "0004B8", "0004B9", "0004BA", "0004BB", "000505"],
                    ["0005D7", "0005D8", "0005D9", "0005DA", "0005DB", "0005DC", "0005DD", "0005DE"],
                    ["00064A", "00064B", "00064C", "00064D", "00064E", "00064F", "000650", "000651"],
                    ["000D89", "000D8A", "000D8B", "000D8C", "000D8D", "000D8E", "000D8F", "000D90"]]
TINA_BARRELS = [[f"{n:06X}" for n in range(0x78D, 0x7AB)]]
SLUG_PART, SLUGS = ("Remington870.esp", "000BF1"), ("WeaponBalance.esp", "000901")
M9 = "combinedarmsnv.esp", "00A94A"


def only_one(game, gun):
    """A new one, and no other of its kind: the function that fits a part takes any of them."""
    if have := int(game.number(f"player.getitemcount {gun}")):
        game.run(f"player.unequipitem {gun}", f"player.removeitem {gun} {have}", "!wait 0.5")
    game.run(f"player.additem {gun} 1", "!wait 0.5", f"player.equipitem {gun}", "!wait 1.5")
    game.ready()        # closes the view that some guns open


def in_hand(game, gun):
    for _ in range(4):
        held = game.state()["gun"]
        if held and held["id"] == gun:
            if "parts" not in held:
                raise CantTell("this Console Bridge doesn't list the attachments, 0.4.2 does")
            return held
        game.run(f"player.equipitem {gun}", "!wait 1.5")
    raise CantTell(f"{gun} never was in hand")


def fit(game, gun, part):
    """Fits an attachment to the gun, which has to be the only one of its kind, and returns the gun as it is then in hand."""
    game.run(f"player.unequipitem {gun}", "!wait 0.7", f'player.cf "ObjectReference.AttachModToInventoryItem" {gun} {part}', "!wait 0.7",
             f"player.equipitem {gun}", "!wait 1.5")
    held = in_hand(game, gun)
    if part not in held["parts"]:
        raise CantTell(f"{part} didn't go on the gun, which has {held['parts']}")
    return held


def same_damage(id, gun, families, wanted, swap):
    @check(id, fault=wrong_item(*swap))
    def run(game, kit):
        form = game.form(*gun)
        only_one(game, form)
        fitted = in_hand(game, form)["parts"]
        family = next((f for f in families if any(game.form(gun[0], b) in fitted for b in f)), None)
        if not family:
            raise CantTell(f"none of the known barrels is on it: {fitted}")
        found = {}
        for barrel in family:
            held = fit(game, form, game.form(gun[0], barrel))
            if "explosion_damage" not in held:
                raise CantTell("this Console Bridge doesn't list the damage of the round's explosion")
            found[barrel] = held["damage"] + held["ammo_damage"], held["explosion_damage"]
        wrong = {b: d for b, d in found.items() if abs(sum(d) - wanted) > 1}
        if wrong:
            raise Wrong(f"{len(wrong)} of {len(found)} barrels don't have {wanted} damage: "
                        f"{', '.join(f'{b} has {d[0]:g} + {d[1]:g}' for b, d in wrong.items())} (round + explosion).")
        one = found[family[0]]
        return f"All {len(found)} barrels do {wanted} damage: {one[0]:g} from the round and {one[1]:g} from its explosion."


same_damage("whalegun-barrels-2", WHALEGUN, WHALEGUN_BARRELS, 190, ((WHALEGUN[0], "0004B8"), (WHALEGUN[0], "0004BD")))
same_damage("tina-barrels-2", TINA, TINA_BARRELS, 70, ((TINA[0], "00079C"), (TINA[0], "0005F3")))      # an ordinary round, which doesn't explode


@contextlib.contextmanager
def target(game, armor):
    """Someone in this armor who stands still in front of the player, with enough health for many hits. A new raider, because
    the range's own Gunners don't put anything on."""
    game.ready(OPEN)
    before = [a["id"] for a in game.actors()]
    new, base, worn = [], game.form(*SHOOTER), game.form(*armor)
    game.run("tcai")        # nobody fights: the raider would attack at once, and can knock the gun out of the player's hands
    try:
        game.run(*(f"{a}.disable" for a in before), f"player.placeatme {base} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in before and a["base"] == base]
        if not new:
            raise CantTell("no target appeared")
        ref = new[0]
        game.run(f"{ref}.removefromallfactions", f"{ref}.stopcombat", f"{ref}.setav aggression 0", f"{ref}.removeallitems", "!wait 1",
                 f"{ref}.additem {worn} 1", f"{ref}.modav health 5000", "!wait 1")
        for _ in range(4):
            game.run(f"{ref}.equipitem {worn}", "!wait 1.5")
            if game.number(f"{ref}.getequipped {worn}"):
                break
        else:
            raise CantTell(f"the target doesn't put on {worn}")
        game.run(f"{ref}.setrestrained 1", "!wait 0.5")
        yield ref
    finally:
        game.run("tcai", *(f"{r}.disable" for r in new), *(f"{a}.enable" for a in before), "!wait 2")


def against_armor(game, gun, ammo, wanted, slack, what):
    """Hits to the body that a Gunner with 100 health takes, in medium and in heavy armor."""
    game.reload()       # after the barrel checks, shots went anywhere, although the player looked at the target
    found = {}
    for name, armor in (("medium", MEDIUM), ("heavy", HEAVY)):
        with target(game, armor) as ref:
            game.hold(gun, ammo, 50)
            hits, body = [], []
            while len(body) < 3 and (fired := 50 - game.state()["gun"]["carried"]) < 20:     # from the hip, a slug often misses the chest
                hits += game.shoot(ref, 5)[0]
                body = [float(h["damage"]) for h in hits if h["part"] == "torso"]
        if len(body) < 3:
            raise CantTell(f"only {len(body)} hits on the body in {name} armor, from {fired} rounds, {game.aimed} degrees off. All hits: {[h['part'] for h in hits]}")
        found[name] = max(0.01, statistics.median(body))
    said = ", ".join(f"{damage:.0f} in {name} armor, so {math.ceil(100 / damage)} hits kill" for name, damage in found.items())
    if any(abs(math.ceil(100 / d) - wanted) > slack for d in found.values()):
        raise Wrong(f"{what} to the body does {said} a Gunner with 100 health. It should take about {wanted}.")
    return f"{what} to the body does {said} a Gunner with 100 health."


@check("sg-medium", fault=wrong_item(HEAVY, JUMPSUIT), left="Say whether buckshot feels like the right niche or just useless.")
def buckshot(game, kit):
    gun = game.form(*SHOTGUN)
    only_one(game, gun)
    return against_armor(game, gun, game.form(*SHELLS), 10, 1, "A full blast from the Remington 870")


@check("sg-slug", fault=wrong_item(SLUG_PART, ("Remington870.esp", "000BEE")))
def slug(game, kit):
    gun, slugs = game.form(*SHOTGUN), game.form(*SLUGS)
    only_one(game, gun)
    game.carry(slugs, 50)
    held = fit(game, gun, game.form(*SLUG_PART))
    if held["ammo"] != slugs:
        raise Wrong(f"With the slug part, the Remington 870 takes {held['ammo_name'] or held['ammo']}, not 12 gauge slugs.")
    return "The Remington 870 takes 12 gauge slugs with the part. " + against_armor(game, gun, slugs, 2, 0, "A slug")


# Leaves only what is in the magazine, so the reload can't fill it.
NOTHING_TO_RELOAD = replaced("carry", lambda carry: lambda item, count: carry(item, 1 if count == 100 else count))


def reloads(id, *guns):
    @check(id, fault=NOTHING_TO_RELOAD, left="Watch the hands once during such a reload.")
    def run(game, kit):
        said = []
        with nobody_near(game):     # magazines are only filled up in peace
            for name, gun in guns:
                form = game.form(*gun)
                only_one(game, form)
                ammo = in_hand(game, form)["ammo"]
                if ammo == "00000000":
                    raise CantTell(f"the {name} came without ammo")
                full = game.hold(form, ammo, 200)["loaded"]
                for _ in range(3):
                    game.shots()
                game.settle()
                left = game.state()["gun"]["loaded"]
                if not 0 < left < full:
                    raise CantTell(f"the {name} had {left} of {full} rounds after three shots")
                game.carry(ammo, 100)
                spares_filled(game)      # without a full spare magazine a reload takes three times as long, or is refused
                states = game.watch(7, first=("!press ReadyWeapon",))
                after = states[-1]["gun"]
                busy = [s["time"] for s in states if s["gun_state"] == 4]
                if not after or after["loaded"] < after["capacity"]:
                    raise Wrong(f"The {name} didn't reload with {left} of {full} rounds left: it has {after and after['loaded']} seven seconds after R.")
                said.append(f"The {name} goes from {left} to {after['loaded']} rounds in about {busy[-1] - busy[0]:.1f} seconds." if busy
                            else f"The {name} goes from {left} to {after['loaded']} rounds.")
        return " ".join(said)


reloads("tac-reload-g3-m9", ("HK G3", G3), ("Beretta M9", M9))
reloads("tac-reload-mp5", ("HK MP5", MP5))


P320 = "mwm19.esp", "000800"        # semi only in tools/attachment-pass/guns-modes.tsv. A receiver no longer changes a gun's modes


@check("recv-semi", fault=wrong_item(P320, M4), left="Read the message once: \"This gun has one fire mode\".")
def semi_only(game, kit):
    gun = game.form(*P320)
    only_one(game, gun)
    held = game.hold(gun, in_hand(game, gun)["ammo"], 200)
    before = (game.log("SelectFire") or "").count("is now in")
    game.settle()
    game.run("!press 78", "!wait 1")
    switched = (game.log("SelectFire") or "").count("is now in") > before
    fired = game.shots(1)
    if switched or held["automatic"] or fired != 1:
        raise Wrong(f"The SIG Sauer P320 {'switched' if switched else 'did not switch'}, and holding the trigger for a second fired {fired}. It is semi only.")
    return "N doesn't switch the SIG Sauer P320, which is semi only, and holding the trigger fires 1 round."
