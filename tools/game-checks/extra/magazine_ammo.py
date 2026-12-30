"""The ammo of each magazine: Magazines 0.8.0, Ammo Switch 0.2.0 and, for the pouches, Rig 0.5.0.

python check.py --file extra/magazine_ammo.py ...

magazine-pouch-ammo uses the rig's screen, so it needs PrismaUI and the PC."""
import contextlib
import functools
import json
import re
import sys
from pathlib import Path

from checks import GHOUL, M4, RIFLE_AMMO, SHELLS, SHOTGUN, Wrong, check, in_mode, m4, up_close
from session import CantTell

sys.path.append(str(Path(__file__).parent))      # for rig.py

AP_AMMO, SLUGS = ("AmmoSwitch.esp", "000802"), ("WeaponBalance.esp", "000901")
B, H = 66, 72
broken = {"rest": False, "no_choice": False}


def instead(name):
    @contextlib.contextmanager
    def fault(game, kit):
        broken[name] = True
        try:
            yield
        finally:
            broken[name] = False
    return fault


def alone(run):
    """The room's people hear shots and fight the player."""
    @functools.wraps(run)
    def check_alone(game, kit):
        people = [a["id"] for a in game.actors()]
        game.run(*(f"{p}.disable" for p in people), "!wait 2")
        try:
            return run(game, kit)
        finally:
            game.run(*(f"{p}.enable" for p in people), "!wait 1")
    return check_alone


def held(game):
    gun = game.state()["gun"]
    if not gun:
        raise CantTell("no gun in hand")
    return gun["ammo"], gun["loaded"]


def choose(game, ammo):
    """B until Magazines says that this ammo goes in next."""
    for _ in range(4):
        old = len(game.log("Magazines") or "")
        if not broken["no_choice"]:
            game.run(f"!press {B}", "!wait 0.3")
        said = re.findall(r"ammo choice for gun [0-9A-F]{8}: ([0-9A-F]{8}) next", (game.log("Magazines") or "")[old:])
        if said and said[-1] == ammo:
            return
        if broken["no_choice"]:
            return
    raise Wrong(f"B never chose {ammo}. Magazines last said: {said or 'nothing'}.")


def reload(game, seconds=3.5):
    game.run("!press ReadyWeapon", f"!wait {seconds}")
    return held(game)


def standard(game):
    """The M4A1 with a full magazine of its own ammo, and armor-piercing rounds in the backpack."""
    normal, piercing = game.form(*RIFLE_AMMO), game.form(*AP_AMMO)
    game.carry(piercing, 200)
    m4(game)
    in_mode(game, "semi")
    game.run("!wait 6")         # peace, so no magazine is left over from an earlier check
    if held(game)[0] != normal:
        choose(game, normal)
        reload(game)
    if held(game)[0] != normal:
        raise CantTell("the M4A1 didn't take its own ammo at the start")
    return normal, piercing


@check("magazine-choice", fault=instead("no_choice"))
@alone
def choice(game, kit):
    """B changes nothing by itself. R then loads what was chosen, also into a gun with a full magazine."""
    normal, piercing = standard(game)
    full = held(game)[1]
    choose(game, piercing)
    game.run("!wait 3")
    if held(game) != (normal, full):
        raise Wrong(f"B alone changed the gun from {(normal, full)} to {held(game)}.")
    after = reload(game)
    if after != (piercing, full):
        raise Wrong(f"After choosing {piercing} and pressing R, the gun has {after[1]} rounds of {after[0]} instead of {full}.")
    choose(game, normal)
    back = reload(game)
    if back != (normal, full):
        raise Wrong(f"After choosing {normal} again and pressing R, the gun has {back[1]} rounds of {back[0]} instead of {full}.")
    return f"B leaves the gun as it is, and R then loads {full} armor-piercing rounds, and the usual ones again after another B."


@check("magazine-keeps", fault=instead("rest"))
@alone
def keeps(game, kit):
    """A half-used magazine goes back in with its rounds and ammo. All within the 5 seconds of peace after a shot."""
    normal, piercing = standard(game)
    choose(game, piercing)
    _, full = reload(game)
    # In one go, because the answers of a server copy take so long that the 5 seconds of peace pass in between.
    shot = "!press PrimaryAttack 0.1", "!wait 0.5"
    swap = f"!press {B}", "!wait 0.3", "!press ReadyWeapon", "!wait 2.8"
    # Three shots between the swaps: the first one can come before the gun is up again, and then peace comes in the middle.
    rest = ("!wait 7",) if broken["rest"] else ()       # tops everything up
    said = game.run(*shot * 4, "!state", *swap, "!state", *shot * 3, *rest, *swap, "!state")
    used, other, again = ((g["ammo"], g["loaded"]) for g in (json.loads(s)["gun"] for s in said if s.lstrip().startswith("{")))
    if used[0] != piercing or used[1] >= full:
        raise CantTell(f"after four shots the gun has {used} of {full}")
    if other[0] != normal:
        raise Wrong(f"The usual ammo was chosen, but the gun has {other}.")
    if again != used:
        raise Wrong(f"The armor-piercing magazine went out with {used[1]} of {full} rounds and came back as {again}.")
    return f"A magazine that went out with {used[1]} of {full} armor-piercing rounds came back with {again[1]}, also armor-piercing."


@check("magazine-ammo-saved", fault=instead("rest"))
@alone
def saved(game, kit):
    """Save and load with armor-piercing rounds in the gun and a choice made."""
    normal, piercing = standard(game)
    choose(game, piercing)
    reload(game)
    game.shots()
    before = held(game)
    game.reload()
    game.run("!wait 1")
    if broken["rest"]:
        m4(game)
        choose(game, normal)
        reload(game)
    after = held(game)
    if after[0] != piercing:
        raise Wrong(f"The gun was saved with {before} and loaded with {after}.")
    return f"The gun was saved with {before[1]} armor-piercing rounds and loaded with {after[1]}."


def blast(game, shell):
    """The pellets of one shot at a ghoul close by, as Damage Threshold counted them."""
    ghoul = up_close(game, GHOUL, 100)
    ammo, loaded = held(game)
    if ammo != shell or not loaded:
        raise Wrong(f"The shotgun should have {shell}, but has {loaded} of {ammo}.")
    hits, _ = game.shoot(ghoul, 1, "Pelvis")
    if not hits:
        raise CantTell("the shot didn't hit the ghoul")
    return int(hits[0]["pellets"]), len(hits)


@check("shotgun-shells", fault=instead("no_choice"))
def shells(game, kit):
    """Buckshot, slugs and buckshot again in the Remington 870, which has a tube and no magazines."""
    buckshot, slugs = game.form(*SHELLS), game.form(*SLUGS)
    game.carry(slugs, 50)
    game.hold(game.form(*SHOTGUN), buckshot, 100)
    game.run("!wait 6")
    seen = []
    for shell, wanted in ((buckshot, 8), (slugs, 1), (buckshot, 8)):
        if held(game)[0] != shell:
            choose(game, shell)
            reload(game, 1)
            for _ in range(12):         # one shell at a time
                game.run("!wait 1")
                if held(game)[1] >= 4:
                    break
            game.settle()
        pellets, hit = blast(game, shell)
        seen.append(f"{pellets} ({hit} hit)")
        if pellets != wanted or hit > wanted:
            raise Wrong(f"A shot with {shell} has {pellets} pellets, of which {hit} hit, instead of {wanted}. All shots: {', '.join(seen)}.")
        game.run("!wait 6")
    return f"Buckshot, slugs and buckshot again have {', '.join(seen)} pellets."


@check("magazine-pouch-ammo", fault=instead("no_choice"), pc=True)
def pouch(game, kit):
    """One of the two pouches for primary 1 gets armor-piercing rounds on the rig's screen. The next fight has one of each."""
    import rig
    piercing = game.form(*AP_AMMO)

    def choose_on_rig(game, *line):
        # As in rig-screen: the first magazine pouch.
        rig.keys(game, *[rig.LEFT] * 9, *[rig.RIGHT] * 4, rig.UP, rig.UP, *line, rig.E)

    @rig.alone
    def run(game, kit):
        rig.outfit(game, (AP_AMMO, 200))
        game.run(f"!press {H}", "!wait 1.5")
        if not game.state()["paused"]:
            raise CantTell("H didn't open the rig screen")
        try:
            # The pouch keeps its choice from a run before, so the fault puts the usual ammo in.
            choose_on_rig(game, *(() if broken["no_choice"] else (rig.DOWN,)))
            rig.picture(game, "pouch-ammo")
        finally:
            rig.keys(game, rig.ESCAPE)
        game.run("!wait 5")             # 3 seconds to fill it
        m4(game)
        in_mode(game, "semi")
        old = len(game.log("Magazines") or "")
        game.shots()
        said = re.findall(r"gun ([0-9A-F]{8}), ammo ([0-9A-F]{8}): (\d+) loaded, spares (.*)", (game.log("Magazines") or "")[old:])
        if not said:
            raise CantTell("Magazines didn't say what the spares are")
        spares = re.findall(r"(\d+) of ([0-9A-F]{8})", said[0][3])
        if sorted(a == piercing for _, a in spares) != [False, True]:
            raise Wrong(f"One pouch has armor-piercing rounds and one the usual ones, but the spares of {game.form(*M4)} are {said[0][3]}.")
        choose(game, piercing)
        after = reload(game)
        if after[0] != piercing:
            raise Wrong(f"The armor-piercing magazine was chosen, but the gun has {after}.")
        if not broken["no_choice"]:     # the middle of the radial menu shows what goes in next
            import radial_menu
            game.run(f"!press {radial_menu.wheel_key(game)} 4", "!wait 0.8")
            rig.picture(game, "wheel-next-magazine")
            game.run("!wait 4")
        return f"With one pouch set to armor-piercing rounds, a fight starts with {said[0][3]}, and B and R load the armor-piercing one."
    try:
        return run(game, kit)
    finally:
        # The choice outlasts the check, and later ones count on two pouches of the usual ammo.
        game.run("!wait 7", f"!press {H}", "!wait 1.5")     # the rig is locked until the fight is over
        if game.state()["paused"]:
            try:
                choose_on_rig(game)
            finally:
                rig.keys(game, rig.ESCAPE)
