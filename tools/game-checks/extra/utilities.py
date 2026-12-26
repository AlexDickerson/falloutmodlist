"""Do the utility mods that leaned on Papyrus Common Library work in this build?

python check.py --file extra/utilities.py ...

The check calls the mod's own script function, not the prompt's key, so a person still has to press that once. On December 25, 2026
it failed without the library: the script's calls to it find nothing, and Take all moves nothing.

Simple FOV Slider isn't covered. SetViewmodelFOV works without the library, seen in pictures of the gun at 80 and 110, but comparing
such pictures automatically failed: the gun is raised in one and lowered in the next."""
from checks import OPEN, RIFLE_AMMO, SHOOTER, CantTell, Wrong, check, replaced

TAKE_ALL = "AlternativeActivationPrompts:Utilities:InventoryUtility.RemoveAllItemsEx"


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
        game.run(f'cgf "{TAKE_ALL}" {body} 14', "!wait 3")
        left, got = game.number(f"{body}.getitemcount {ammo}"), game.number(f"player.getitemcount {ammo}") - had
    finally:
        game.run("tcai", *(f"{n}.disable" for n in new), "!wait 1")
    if left or got != has:
        raise Wrong(f"Take all left {left:g} of {has:g} rounds on the body, and the player got {got:g}.")
    return f"Take all moved all {has:g} rounds from a body to the player."
