"""PRs 288 and 291, Rig 0.3.4 and Magazines 0.6.11: the first rig comes with a gun, and without layouts nothing is limited. A gun emptied by
the first shot of a fight stays empty. Two runs, not with --no-ui:

python check.py --file extra/rig_rules.py --only rig-first-gun,empty-after-first-shot --list <new plugins> ...
python check.py --file extra/rig_rules.py --only rig-no-layouts --list <the same, and a folder with an empty F4SE\\Plugins\\Rig_Layouts.txt> ...

rig-first-gun needs a character who never had a rig, so it can't share a game with rig-given. The second run leaves out the
plugins check, because the missing layouts are a warning in the log."""
import contextlib
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import M4, MP5, Wrong, check, in_mode, m4        # noqa: E402
from session import CantTell        # noqa: E402

KNIFE = "Fallout4.esm", "0913CA"


@check("rig-first-gun", fresh=True)
def first_gun(game, kit):
    """No --prove: a character gets the first rig only once, so a second run in the same game means nothing."""
    import rig
    own = lambda: int(game.number(f"player.getitemcount {game.form(*rig.SCAVENGER)}"))
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    if own():
        raise CantTell("the character has the rig already")
    game.reload()       # Rig does nothing before the first load, and this check runs before the harness's own
    game.run(*(f"player.additem {game.form(*i)} 2" for i in (KNIFE, rig.FRAG, rig.MINE)), "!wait 1", f"player.equipitem {game.form(*KNIFE)}", "!wait 3")
    if own():
        raise Wrong("A knife, grenades and mines already bring the first rig.")
    game.run(f"player.additem {game.form(*M4)} 1", "!wait 3")
    if own() != 1:
        raise Wrong(f"With a gun in the backpack the character has {own()} rigs instead of 1.")
    game.reload()
    game.run(f"player.additem {game.form(*M4)} 1", "!wait 3")
    if own() != 1:
        raise Wrong(f"After a load and another gun the character has {own()} rigs.")
    return "A knife, grenades and mines bring no rig, a gun in the backpack brings one, and a load and another gun bring no second one."


@check("rig-no-layouts")
def no_layouts(game, kit):
    """The proof is the same check with the layouts in place, which can't tell."""
    import rig
    log = game.log("Rig") or ""
    warned = log.count("No armor layouts resolved")
    if not warned:
        raise CantTell("Rig has its layouts in this run; it needs --list with an empty F4SE\\Plugins\\Rig_Layouts.txt")
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2", "player.unequipall", "player.removeallitems", "!wait 1", f"player.additem {game.form(*rig.FRAG)} 5", "!wait 0.5")
    m4(game)
    grenade, thrown = game.form(*rig.FRAG), []
    since = rig.length(game)
    with rig.fight(game):
        for _ in range(3):
            game.run(f"player.equipitem {grenade}", "!wait 1.5")
            before = game.number(f"player.getitemcount {grenade}")
            game.run("!press Melee 1.2", "!wait 4")
            thrown.append(int(before - game.number(f"player.getitemcount {grenade}")))
        refused = rig.said(game, r"(.* in a fight: refused.*)", since)
    game.run(*(f"{p}.enable" for p in people), "!wait 1")
    if not any(thrown):
        raise CantTell("no grenade was thrown at all")
    if thrown != [1, 1, 1] or refused or warned != 1 or "aid in a fight is free, grenades are free" not in log:
        raise Wrong(f"Without layouts, three throws in a fight threw {thrown}, refused {refused}, and the log warned {warned} times.")
    return "Without layouts, three grenades could be thrown in one fight, and the log warned once."


reloaded = {"on": False}


@contextlib.contextmanager
def by_hand(game, kit):
    """Reloads the gun before it is put away."""
    reloaded["on"] = True
    try:
        yield
    finally:
        reloaded["on"] = False


@check("empty-after-first-shot", fault=by_hand)
def first_shot(game, kit):
    """One round in the gun, out of a fight. Firing it starts the tracking, and another gun is taken in hand and put away before 5 quiet seconds are over.
    It also passes with Magazines 0.6.10, so it catches a refilled gun but doesn't show that the fault of ALE-315 is fixed."""
    import rig
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    try:
        rig.outfit(game)
        gun, other = game.form(*M4), game.form(*MP5)
        game.run(f"player.additem {other} 1", "!wait 0.5")
        m4(game)
        in_mode(game, "semi")
        for _ in range(60):
            if game.state()["gun"]["loaded"] <= 1:
                break
            game.shots(0.1)
        if (left := game.state()["gun"]["loaded"]) != 1:
            raise CantTell(f"the gun has {left} rounds instead of 1")
        game.run("!wait 7")     # the tracking of these shots ends
        since = len(game.log("Magazines") or "")
        said = game.run("!press PrimaryAttack 0.1", "!wait 0.6", "!state", *(("!press ReadyWeapon", "!wait 3") if reloaded["on"] else ()),
                        f"player.equipitem {other}", "!wait 1.3", "!state", f"player.equipitem {gun}", "!wait 1.5", "!state")
        fired, away, back = (json.loads(o)["gun"] for o in said if o.startswith("{"))
        told = (game.log("Magazines") or "")[since:].strip().replace("\n", " | ")
    finally:
        game.run(*(f"{p}.enable" for p in people), "!wait 1")
    if fired["loaded"] or away["id"] != other or back["id"] != gun:
        raise CantTell(f"after the shot the gun had {fired['loaded']} rounds, then {away['id']} and {back['id']} were in hand")
    if back["loaded"]:
        raise Wrong(f"The gun was emptied, put away and taken out again, and has {back['loaded']} rounds. Log: {told}")
    return "A gun emptied by the first shot of a fight is still empty after another gun was in hand."
