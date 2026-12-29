"""Whole areas loaded by list (plugins/area-cells 0.5.0), and room for the people in them (Engine Fixes 0.10.0).

python check.py --file extra/area_cells.py --list changes.json --no-ui --fresh ...

The list needs both builds under "add", and {"ini": {"fallout4custom.ini": {"General": {"uExterior Cell Buffer": 200}}}}.
Set AREA_CELLS_PICTURES to a folder to keep pictures of the edges and the far end, for a person to judge."""
import contextlib
import os
import re
from pathlib import Path

from checks import Wrong, check
from session import CantTell

ROOM = "DebugRange"
# West, east, south and north. Each is on one list only, or nearer to that area's center.
CORNERS = {"Beacon Hill": ((0, -4), (6, 1), (1, -5), (2, 1)), "Cambridge": ((-8, -2), (5, 4), (-7, -3), (-5, 7))}


def pid(game):
    slot = str(game.slots.slot(game.claim, game.copy))      # before state(), because both take the same lock
    with game.slots.state() as (state, _):
        return state["games"][slot]["process"][0]


def status(game):
    text = game.run("AreaCellsStatus")[0]
    found = re.search(r"AreaCells: (on|off), loaded: (.*), grid (\d+), buffer (\d+)", text)
    if not found:
        raise CantTell(f"AreaCellsStatus answered: {text[:200]!r}")

    def cells(label):
        line = re.search(rf"^.*{label}: (.*)$", text, re.M)
        return None if not line else [] if line[1].strip() == "none" else line[1].split()
    times = re.search(r"median ([\d.]+) ms, slowest twentieth over ([\d.]+) ms", text)
    sets = re.search(r"animation sets: (\d+) loaded, most (\d+), refused (\d+)", text)
    return {"sets": tuple(map(int, sets.groups())) if sets else None, "loaded": found[2], "grid": int(found[3]), "attached": cells(r"attached \d+"), "missing": cells("listed but not attached"),
            "extra": cells("attached but not listed"), "frame": tuple(map(float, times.groups())) if times else None}


def go(game, x, y):
    """By way of the test room, so that every arrival is a journey behind a loading screen."""
    game.run(f"coc {ROOM}", "!wait 6")
    game.run(f"cow Commonwealth {x} {y}", "!wait 15")
    return status(game)


def whole(s, area):
    if s["loaded"] != area:
        raise Wrong(f"Loaded is {s['loaded']}, not {area}.")
    if s["missing"] or s["extra"]:
        raise Wrong(f"{area}: not attached {s['missing']}, attached without being listed {s['extra']}.")


@contextlib.contextmanager
def switched_off(game, kit):
    game.run("AreaCellsOff")
    try:
        yield
    finally:
        game.run("AreaCellsOn")


@check("area-cells-list", fault=switched_off)
def lists(game, kit):
    """From every corner of an area the same cells are attached: those on its list."""
    told = []
    for area, corners in CORNERS.items():
        for corner in corners:
            s = go(game, *corner)
            whole(s, area)
        told.append(f"{area}: {len(s['attached'])} cells, grid {s['grid']}, animation sets (now, most so far, refused) {s['sets']}")
    return f"Exactly the listed cells are attached from four corners each. {'; '.join(told)}."


@check("area-cells-standard", fault=None)
def standard(game, kit):
    """To the standard loader and back."""
    game.run("AreaCellsOff")
    try:
        s = go(game, *CORNERS["Beacon Hill"][1])
        if s["grid"] != 5 or len(s["attached"]) != 25:
            raise Wrong(f"Switched off, the grid is {s['grid']} with {len(s['attached'])} cells, not 5 with 25.")
    finally:
        game.run("AreaCellsOn")
    whole(go(game, *CORNERS["Beacon Hill"][1]), "Beacon Hill")
    return "Switched off, the game loads its 25 cells; switched on again, all of Beacon Hill."


@check("area-cells-save", fault=None)
def save(game, kit):
    """Saves in an area, loads it from the test room and from another area."""
    whole(go(game, *CORNERS["Beacon Hill"][1]), "Beacon Hill")
    game.run("save AreaCellsTest", "!wait 4")
    for away in (None, CORNERS["Cambridge"][0]):
        if away:
            go(game, *away)
        else:
            game.run(f"coc {ROOM}", "!wait 6")
        game.run("load AreaCellsTest", "!wait 25")
        whole(status(game), "Beacon Hill")
    return "A save made in Beacon Hill has the whole area again, loaded from an interior and from Cambridge."


@check("area-cells-time", fault=None)
def time(game, kit):
    """Frame times from the same spots: the game's 25 cells against the whole area. Not a verdict, only numbers."""
    told = []
    for area, corners in CORNERS.items():
        for corner in corners[:2]:
            result, sets = {}, {}
            for command, name in (("AreaCellsOff", "25 cells"), ("AreaCellsOn", "whole area")):
                game.run(command)
                go(game, *corner)
                game.run("!wait 12")            # 600 frames, after the loading
                s = status(game)
                result[name], sets[name] = s["frame"], s["sets"]
            told.append(f"{area} {corner[0]},{corner[1]}: " + ", ".join(f"{n} {f[0]:.1f} ms (slow ones {f[1]:.1f})" for n, f in result.items()) + f", animation sets {sets}")
    return "; ".join(told) + "."


# Ten of each on top of the people of Cambridge, all with other guns and bodies
GROUPS = ("0002898B", "000DE969", "000D228A", "0007533A", "0016015D", "00083AD6", "0002FB88", "00075337", "00106B07", "000EF3F2",
          "000E9293", "00075338", "0005A9C1", "000CE986", "00088F14")
limit = {"sets": 127}


@contextlib.contextmanager
def higher_limit(game, kit):
    limit["sets"] = 9999
    try:
        yield
    finally:
        limit["sets"] = 127


def animation_sets(game):
    """Loaded now, most so far, refused, without numbers"""
    found = re.search(r"animation sets: (\d+) loaded, most (\d+), refused (\d+), without numbers (\d+)", game.run("AreaCellsStatus")[0])
    if not found:
        raise Wrong("Engine Fixes doesn't tell the animation sets: it is missing, older than 0.10.0, or bAnimationSets is off.")
    return tuple(map(int, found.groups()))


@check("animation-sets", fault=higher_limit)
def crowd(game, kit):
    """More animation sets than the game can hold by itself, which crashes there. Then two journeys away and back, after which they have to be gone."""
    go(game, -2, 0)
    start = animation_sets(game)[0]
    game.run("tgm", "tcl")
    try:
        for form in GROUPS:
            game.run(f"player.placeatme {form} 10", "!wait 5")
        game.run("!wait 30")
        _, most, refused, bare = animation_sets(game)
    finally:
        game.run("tcl", "tgm")
    if refused or bare:
        raise Wrong(f"{refused} animation sets were refused and {bare} got no numbers, with at most {most} loaded.")
    if most <= limit["sets"]:
        raise Wrong(f"At most {most} animation sets were loaded, not more than {limit['sets']}.")
    left = []
    for _ in range(2):      # from inside the test room the game keeps Cambridge in its buffer, so only coming back tells
        go(game, -2, 0)
        left.append(animation_sets(game)[0])
    if left[-1] > start + 20:       # the people of Cambridge themselves differ a little each time
        raise Wrong(f"{most} animation sets at most, and after two journeys away and back still {left}; Cambridge alone had {start}.")
    return f"{most} animation sets at once, {start} before the crowd, {left[-1]} after two journeys away and back, none refused."


if os.environ.get("AREA_CELLS_PICTURES"):
    @check("area-cells-look", fault=None, left="look at the pictures: ground past the edges, buildings at the far end")
    def look(game, kit):
        """From each corner, 40 m up, to all four sides, with the whole area and with the game's own loading."""
        import pictures
        folder, count = Path(os.environ["AREA_CELLS_PICTURES"]), 0
        folder.mkdir(parents=True, exist_ok=True)
        process = pid(game)
        game.run("tgm", "tm")
        try:
            for command, name in (("AreaCellsOn", "whole"), ("AreaCellsOff", "game")):
                game.run(command)
                for area, corners in CORNERS.items():
                    for corner in corners:
                        go(game, *corner)
                        z = game.number("player.getpos z")
                        game.run("tcl", f"player.setpos z {z + 2800:.0f}", "set gamehour to 12", "!wait 2")
                        game.run('cgf "Game.ForceFirstPerson"', "!wait 1")     # a journey ends in third person
                        for heading in (0, 90, 180, 270):
                            game.run(f"player.setangle z {heading}", "player.setangle x 10")
                            pictures.save(pictures.steady(process, 3)[0], folder / f"{area}--{corner[0]}_{corner[1]}--{heading:03}--{name}.jpg")
                            count += 1
                        game.run("tcl")
        finally:
            game.run("AreaCellsOn", "tm", "tgm")
        return f"{count} pictures in {folder}."


WEATHERS = {"clear": "2b52a", "rain": "1ca7e4"}


def white(path):
    """Share of the lower two thirds that is burnt out."""
    from PIL import Image
    with Image.open(path) as image:
        grey = image.convert("L")
        lower = grey.crop((0, grey.height // 3, grey.width, grey.height))
        return sum(lower.histogram()[240:]) / (lower.width * lower.height)


if os.environ.get("AREA_CELLS_WATER"):
    @check("area-cells-water", fault=None, left="look at the pictures: where distant water begins, and whether it is burnt out")
    def water(game, kit):
        """The river at the southern edge of Cambridge, after many journeys, with and without the fix for lights on water."""
        import pictures
        folder = Path(os.environ["AREA_CELLS_WATER"])
        folder.mkdir(parents=True, exist_ok=True)
        process, told, burnt = pid(game), [], {"fixed": [], "without": []}

        def look(name):
            for weather, form in WEATHERS.items():
                go(game, -7, -3)
                game.run(f"fw {form}", "set gamehour to 12", "!wait 3")
                z = game.number("player.getpos z")
                game.run("tcl", f"player.setpos z {z + 2800:.0f}", 'cgf "Game.ForceFirstPerson"', "player.setangle z 90", "player.setangle x 10", "!wait 1")
                try:
                    path = folder / f"{name}--{weather}.jpg"
                    pictures.save(pictures.steady(process, 3)[0], path)
                    share = white(path)
                    lights = re.search(r"lights on water: .*", game.run("AreaCellsStatus")[0])
                    told.append(f"{path.stem} {share:.1%} ({lights[0] if lights else 'no word on lights'})")
                    burnt[name.split("-")[0]].append(share > 0.01)
                finally:
                    game.run("tcl")

        game.run("tgm", "tm")
        try:
            for turn in range(1, 7):                    # the white comes and goes, so both take turns
                look(f"fixed-{turn}")
                game.run("AreaCellsWater")
                try:
                    look(f"without-{turn}")
                finally:
                    game.run("AreaCellsWater")
        finally:
                    game.run(f'setini "{setting}" {usual}')
            look("whole-3")
            game.run("AreaCellsOff")
            look("game")
        finally:
            game.run("tm", "tgm")
        if any(burnt["fixed"]):
            raise Wrong(f"Burnt out with the fix {sum(burnt['fixed'])} of {len(burnt['fixed'])} times, without it {sum(burnt['without'])} of {len(burnt['without'])}. {'; '.join(told)}.")
        if not any(burnt["without"]):
            raise CantTell(f"Never burnt out, not even without the fix. {'; '.join(told)}.")
        return f"Burnt out 0 of {len(burnt['fixed'])} times with the fix, {sum(burnt['without'])} of {len(burnt['without'])} without. {'; '.join(told)}. Pictures in {folder}."
