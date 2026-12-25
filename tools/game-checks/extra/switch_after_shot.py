"""N should switch the fire mode soon after a shot. After some shots the game keeps the gun in state 5 for about five seconds,
and Select Fire ignores N for so long. It doesn't happen after every shot, so this fires ten.

python check.py --file extra/switch_after_shot.py ..."""
import contextlib
import json

from checks import Wrong, check, in_mode, m4

SHOTS = 10
wait = {"seconds": 1.5}      # from letting go of the trigger to N


@contextlib.contextmanager
def too_soon(game, kit):
    """Presses N while the gun still fires. Select Fire ignores that on purpose."""
    wait["seconds"] = 0.05
    try:
        yield
    finally:
        wait["seconds"] = 1.5


@check("switch-after-shot", fault=too_soon)
def after_shot(game, kit):
    m4(game)
    ignored, states = 0, []
    for i in range(SHOTS):
        in_mode(game, "semi")
        game.settle()
        hold = (0.1, 1.0)[i % 2]
        before = (game.log("SelectFire") or "").count("is now in")
        said = game.run(f"!press PrimaryAttack {hold}", f"!wait {hold + wait['seconds']}", "!state", "!press 78", "!wait 0.5")
        states.append(json.loads(said[2])["gun_state"])
        ignored += (game.log("SelectFire") or "").count("is now in") == before
    if ignored:
        raise Wrong(f"N did nothing {wait['seconds']} s after {ignored} of {SHOTS} single shots. Gun states then: {states}.")
    return f"N switched {wait['seconds']} s after each of {SHOTS} single shots."
