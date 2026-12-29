"""Whole areas loaded by list (plugins/area-cells 0.1.0).

python check.py --file extra/area_cells.py --list changes.json --no-ui --fresh ...

The list needs the build under "add", and {"ini": {"fallout4custom.ini": {"General": {"uExterior Cell Buffer": 200}}}}.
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
