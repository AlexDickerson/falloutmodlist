"""Sights that hold still with every gun (Weapon Strength 0.4.0 or newer). It compares pictures of the game's window while
aiming, so it needs Windows and Pillow. The fault turns the setting off, and then the M16A2 has to move.

python check.py --file extra/still_sights.py ..."""
import contextlib
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import Wrong, check                     # noqa: E402
from parts_and_reloads import in_hand, only_one     # noqa: E402
from session import CantTell                        # noqa: E402

GUNS = {"M4A1": ("mwiim4.esp", "000001"), "M16A2": ("wzxm4.esp", "0001FE"), "Staccato": ("mwiimike2011.esp", "000F9B")}
STILL = 0.6     # how much two pictures differ on average, of 255; pictures.py calls less than this still
SECONDS = 3.5   # the M16A2's animation takes 3.1


def apply(game, on):
    game.run(f'cgf "MCM.SetModSettingBool" "WeaponStrength" "bSteady:Sights" {int(on)}', "!wait 0.5")
    game.run('cgf "UI.OpenMenu" "PauseMenu"', "!wait 1", 'cgf "UI.CloseMenu" "PauseMenu"', "!wait 1")
    wanted = "held still" if on else "moved by each gun's own animation"
    if not (said := [line for line in (game.log("WeaponStrength") or "").splitlines() if "sights: " in line and "sway of every gun" in line]):
        raise CantTell("Weapon Strength logged nothing about sights, so it is older than 0.4.0")
    if wanted not in said[-1]:
        raise CantTell(f"the setting didn't change: {said[-1]}")


@contextlib.contextmanager
def moving(game, kit):
    apply(game, False)
    try:
        yield
    finally:
        apply(game, True)


def movement(game, name):
    """The largest difference to the first picture while aiming, in the middle of the view."""
    from PIL import ImageChops, ImageStat
    from pictures import take
    with game.slots.state() as (state, _):
        pid = state["games"][str(game.slots.slot(game.claim, game.copy))]["process"][0]
    form = game.form(*GUNS[name])
    for _ in range(8):      # each new one has other attachments
        only_one(game, form)
        game.hold(form, in_hand(game, form)["ammo"], 100)
        game.view("First")
        game.settle()
        game.run(f"!press SecondaryAttack {SECONDS + 6}", "!wait 2.5")
        state = game.state()
        if state["gun_state"] == 6 and "ScopeMenu" not in state["menus"]:
            break
        game.run("!wait 8")     # a scope that fills the screen has a sway of the game's own
    else:
        raise CantTell(f"the {name} never aimed without a scope that fills the screen")

    def middle():
        image = take(pid).convert("L")
        wide, high = image.size
        return image.crop((wide // 4, high // 4, wide * 3 // 4, high * 3 // 4))
    first, most, count, end = middle(), 0.0, 0, time.time() + SECONDS
    while time.time() < end:
        time.sleep(0.15)
        most, count = max(most, ImageStat.Stat(ImageChops.difference(first, middle())).mean[0]), count + 1
    if count < 8:
        raise CantTell(f"only {count} pictures in {SECONDS} seconds")
    if game.state()["gun_state"] != 6:
        raise CantTell(f"the {name} was lowered before the last picture")
    game.run("!wait 5")
    return most


@check("still-sights", fault=moving, alone=True)
def still(game, kit):
    with game.stats("strength"):
        game.set(strength=10)
        found = {name: movement(game, name) for name in GUNS}
    text = ", ".join(f"{name} {moved:.2f}" for name, moved in found.items())
    if found["M4A1"] >= STILL:      # it holds one pose by itself, so something else moves in the picture
        raise CantTell(f"even the M4A1 moves: {text}")
    if wrong := [name for name, moved in found.items() if moved >= STILL]:
        raise Wrong(f"The sights of {' and '.join(wrong)} move while aiming. Difference between pictures: {text}, still is below {STILL}.")
    return f"The sights hold still while aiming. Difference between pictures: {text}, still is below {STILL}."
