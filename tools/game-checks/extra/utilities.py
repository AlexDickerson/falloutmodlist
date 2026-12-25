"""Do the utility mods that lean on Papyrus Common Library work in this build?

python check.py --file extra/utilities.py ...

They call the mods' own script functions, not the menu or the key, so a person still has to look at those once. Needs Pillow.
UTILITIES_PICTURES=<folder> keeps the pictures they take."""
import os
from pathlib import Path

import pictures
from checks import M4, OPEN, RIFLE_AMMO, SHOOTER, CantTell, Wrong, check, replaced

USUAL, WIDE = 80, 110       # the list's own setting, and one that is easy to see
FOV = "SimpleFOVSlider:Utility.SetViewmodelFOV"
TAKE_ALL = "AlternativeActivationPrompts:Utilities:InventoryUtility.RemoveAllItemsEx"


def picture(game, name):
    slot = str(game.slots.slot(game.claim, game.copy))
    with game.slots.state() as (state, _):
        pid = state["games"][slot]["process"][0]
    image, _ = pictures.steady(pid)
    if folder := os.environ.get("UTILITIES_PICTURES"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        pictures.save(image, Path(folder) / f"{name}.jpg")
    return image


def difference(one, other):
    """Of the lower right quarter, where the gun is."""
    from PIL import ImageChops, ImageStat
    wide, high = one.size
    return ImageStat.Stat(ImageChops.difference(one, other).convert("L").crop((wide // 2, high // 2, wide, high))).mean[0]


def set_fov(game, value):
    game.run(f'cgf "{FOV}" {value}', "!wait 1.5")


@check("util-fov", fault=replaced("run", lambda run: lambda *lines: run(*(line for line in lines if FOV not in line) or ["!wait 0.1"])),
       left="Move the viewmodel slider in Simple FOV Slider's own menu once.")
def fov(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    try:
        set_fov(game, USUAL)
        first = picture(game, "fov-80")
        set_fov(game, USUAL)
        still = difference(first, picture(game, "fov-80-again"))
        set_fov(game, WIDE)
        moved = difference(first, picture(game, "fov-110"))
    finally:
        set_fov(game, USUAL)
    said = f"From {USUAL} to {WIDE}, the picture around the gun changes by {moved:.1f} of 255, and by {still:.1f} without a change"
    if moved < 3 * still + 2:
        raise Wrong(f"{said}. So the viewmodel setting does nothing.")
    return f"{said}."


@check("util-take-all", fault=replaced("run", lambda run: lambda *lines: run(*(line for line in lines if TAKE_ALL not in line) or ["!wait 0.1"])),
       left="Use the Take all prompt on a body once.")
def take_all(game, kit):
    ammo, base = game.form(*RIFLE_AMMO), game.form(*SHOOTER)
    game.ready(OPEN)
    before = {a["id"] for a in game.actors()}
    new = []
    try:
        game.run("tcai", f"player.placeatme {base} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in before and a["base"] == base]
        if not new:
            raise CantTell("no raider appeared")
        body = new[0]
        game.run(f"{body}.additem {ammo} 40", f"{body}.kill", "!wait 4")
        has, had = game.number(f"{body}.getitemcount {ammo}"), game.number(f"player.getitemcount {ammo}")
        if has < 40:
            raise CantTell(f"the body holds {has:g} rounds instead of 40")
        game.run(f"!aim {body}", "!wait 1.5")
        picture(game, "prompts-on-a-body")
        game.run(f'cgf "{TAKE_ALL}" {body} 14', "!wait 3")
        left, got = game.number(f"{body}.getitemcount {ammo}"), game.number(f"player.getitemcount {ammo}") - had
    finally:
        game.run("tcai", *(f"{n}.disable" for n in new), "!wait 1")
    if left or got != has:
        raise Wrong(f"Take all left {left:g} of {has:g} rounds on the body, and the player got {got:g}.")
    return f"Take all moved all {has:g} rounds from a body to the player."
