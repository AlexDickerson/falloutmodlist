"""Whether a Stimpak that the game accepts is also used up. rig-aid (rig.py) once saw one that wasn't, and this repeats its steps.
On December 30, 2026 it lost none in 12 fights with Rig 0.3.4 and one in 12 with Rig 0.2.0, and none of 30 outside fights. The game
drops the use after Rig and Field Inventory let it through; why is unknown. Nothing is wasted: the Stimpak stays in the backpack and still counts on the rig.
Each check takes about ten minutes. They need the inventory panel, so not on the server and not with --no-ui.

python check.py --file extra/stimpak_uses.py ..."""
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import rig        # noqa: E402
from checks import Wrong, check        # noqa: E402
from session import CantTell        # noqa: E402

PC_ONLY = True
FIGHTS, USES = 12, 15
LAST = [rig.DOWN] * 9       # Stimpaks are the panel's last row, and Med-X the one above, as in rig-aid


def counts(game, seconds):
    """How many Stimpaks the player carries, every quarter of a second."""
    ask = f"player.getitemcount {game.form(*rig.STIMPAK)}"
    said = game.run(*[ask, "!wait 0.25"] * round(seconds * 4))
    return [int(float(m[-1])) for o in said if (m := re.findall(r">>\s*(-?[\d.]+)", o))]


def use(game, *codes, seconds):
    """Opens the panel, presses the keys and closes it. Returns the counts from then on, while the game goes on."""
    game.run("!press Pipboy", "!wait 1.5")
    if not game.state()["paused"]:
        raise CantTell("the inventory panel didn't open")
    rig.keys(game, *codes, rig.ESCAPE)
    return counts(game, seconds)


def refill(game):
    stimpak = game.form(*rig.STIMPAK)
    game.run(f"player.removeitem {stimpak} {int(game.number(f'player.getitemcount {stimpak}'))}", "!wait 0.5", f"player.additem {stimpak} 5", "!wait 1")


def accepted(game, since):
    return len(re.findall(r"equip 00023736, stack .*: accepted", (game.log("FieldInventory") or "")[since:]))


@check("stimpaks-in-fights")
def in_fights(game, kit):
    """The same keys and pauses as in rig-aid. Two Stimpaks are within reach, so two are gone at the end, and no use is lost."""
    rig.outfit(game, (rig.STIMPAK, 5), (rig.MED_X, 2))
    lost, told = 0, []
    for n in range(FIGHTS):
        refill(game)
        since = rig.length(game)
        with rig.fight(game):
            game.run("player.damageav health 5000", "!wait 0.5")
            steps = [use(game, *LAST, rig.E, rig.E, seconds=1), use(game, *LAST, rig.E, seconds=1), use(game, *LAST, rig.E, seconds=5)]
            log = [a for a, _ in rig.said(game, r"use 00023736 in a fight: (allowed|refused)(?:, (.*))?", since)]
        missed = log.count("allowed") - (5 - steps[-1][-1])
        lost += missed > 0
        told.append(f"{n + 1}: {', '.join(log)}; carried {' | '.join(' '.join(map(str, s)) for s in steps)}")
        for _ in range(10):
            game.run("!wait 1.5")
            if rig.said(game, "fight over", since):
                break
        else:
            raise CantTell("the fight didn't end")
    text = "\n".join(told)
    if lost:
        raise Wrong(f"In {lost} of {FIGHTS} fights an allowed Stimpak wasn't used up.\n{text}")
    return f"In {FIGHTS} fights every allowed Stimpak was used up.\n{text}"


@check("stimpaks-in-peace")
def in_peace(game, kit):
    """One at a time with 4 seconds in between, where the rig limits nothing. What is lost here is not the rig's doing."""
    rig.outfit(game, (rig.STIMPAK, USES + 5), (rig.MED_X, 2))
    lost, told = 0, []
    game.run("player.modav health 20000")
    try:
        for n in range(USES):
            game.run("player.damageav health 3000", "!wait 0.3")
            before, since = counts(game, 0.25)[0], len(game.log("FieldInventory") or "")
            after = use(game, *LAST, rig.E, seconds=4)
            if not accepted(game, since):
                raise CantTell(f"use {n + 1} didn't reach the game")
            lost += after[-1] != before - 1
            told.append(f"{before} to {' '.join(map(str, after))}")
    finally:
        game.run("player.resethealth", "player.modav health -20000", "player.resethealth")
    text = "\n".join(told)
    if lost:
        raise Wrong(f"{lost} of {USES} accepted Stimpaks weren't used up within 4 seconds.\n{text}")
    return f"All {USES} accepted Stimpaks were used up.\n{text}"
