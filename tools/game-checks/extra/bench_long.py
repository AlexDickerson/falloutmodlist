"""Leaving our weapon bench 24 times, which takes about 20 minutes. In long sessions the player sometimes couldn't move after leaving it, with the view
still blurred, until PR 179. IRONMAN_ROUNDS sets another number than 24.

python check.py --file extra/bench_long.py ..."""
import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent))
import weapon_bench as wb                   # noqa: E402
from checks import Wrong, check             # noqa: E402

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

ROUNDS = int(os.environ.get("IRONMAN_ROUNDS", 24))


def sharp(game, name=None):
    """How much detail the picture has. A blurred view has much less."""
    from PIL import ImageFilter, ImageStat
    shot = wb.rig().window_tools().take(wb.rig().pid(game))
    if name:
        wb.rig().picture(game, name)
    middle = shot.convert("L").crop((shot.width // 8, shot.height // 8, shot.width * 7 // 8, shot.height * 5 // 8))
    return round(ImageStat.Stat(middle.filter(ImageFilter.FIND_EDGES)).var[0], 1)


def step(game):
    """Where the player gets with one second of the key, from where the bench left them."""
    start = game.state()["place"]
    game.run("!press Back 1", "!wait 0.4")
    end = game.state()["place"]
    return round(sum((a - b) ** 2 for a, b in zip(start[:2], end[:2])) ** 0.5)


def light(game):
    """Materials in the bag overload the player, and an emptied bag still counts as full until something is added."""
    game.run("player.unequipall", "player.removeallitems", "!wait 0.5", "player.additem 0000000F 1", "!wait 1")


@check("bench-long")
def long(game, kit):
    light(game)
    wb.m4(game)
    start, stuck, steps, detail, menus = game.state()["time"], [], [], [], set()
    for n in range(1, ROUNDS + 1):
        wb.deaf["stuck"] = False
        with wb.bench(game):
            slots = len(wb.page(game)["slots"])
            for _ in range(1 + n % 3):              # look through some slots, open their mods and go back, as a player does
                now = wb.page(game)
                wb.step(game, now["slot"], (now["slot"] + 1) % slots)
                wb.rig().keys(game, wb.E)
                game.run("!wait 1")
                wb.rig().keys(game, wb.DOWN, wb.LEFT)
                game.run("!wait 1")
        game.run("!wait 1")
        state = game.state()
        clear, moved = sharp(game), step(game)
        steps.append(moved)
        detail.append(clear)
        usual = sorted(detail)[len(detail) // 2]
        if moved < 20 or clear < usual * 0.4 or wb.deaf["stuck"]:
            sharp(game, f"bench-long-stuck {n}")
            again = step(game)
            wb.deaf["stuck"] = False
            with wb.bench(game):
                game.run("!wait 1")
            stuck.append(f"round {n}, {state['time'] - start:.0f} s in: first step {moved}, second {again}, detail {clear} (usual {usual}), menus {state['menus']}, camera {state.get('camera')}, "
                         f"after opening and leaving again {step(game)}")
        else:
            menus.add(" ".join(state["menus"]) + f", camera {state.get('camera')}")
        wb.m4(game) if n % 6 == 0 else game.run("!wait 25")
        game.slots.renew(game.claim, 20)
    said = f"{ROUNDS} times in {(game.state()['time'] - start) / 60:.0f} minutes. First steps {min(steps)} to {max(steps)}, detail {min(detail)} to {max(detail)}. After a normal leave: {sorted(menus)}."
    if stuck:
        raise Wrong(f"{len(stuck)} of {said} Stuck: " + " | ".join(stuck))
    return "The player could move and the view was clear after every one, " + said
