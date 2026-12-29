"""PR 288, Rig 0.3.2: the first rig comes with a gun, and without layouts nothing is limited. Two runs, not with --no-ui:

python check.py --file extra/rig_rules.py --only rig-first-gun --list <new plugins> ...
python check.py --file extra/rig_rules.py --only rig-no-layouts --list <the same, and a folder with an empty F4SE\\Plugins\\Rig_Layouts.txt> ...

rig-first-gun needs a character who never had a rig, so it can't share a game with rig-given. The second run leaves out the
plugins check, because the missing layouts are a warning in the log."""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import M4, Wrong, check, m4        # noqa: E402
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
    """The proof is the same check with the layouts in place, which has to fail."""
    import rig
    log = game.log("Rig") or ""
    warned = log.count("No armor layouts resolved")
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
