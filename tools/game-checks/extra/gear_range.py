"""The test range itself: its enemies stay where they were put, two .50 hits kill the Knight, and its benches open.

python check.py --file extra/gear_range.py ..."""
import contextlib
import math
import statistics

from checks import GHOUL, KNIGHT, Wrong, check, replaced, up_close
from session import MENUS, CantTell

BARRETT, BMG = ("combinedarmsnv.esp", "0123A3"), ("Fallout4.esm", "01F279")
# Number in GearTest.esp, then x, y and the way its user looks, from tools/gear-test-cell (ids.json and FURNITURE in build.py).
# The room's own weapon and armor benches aren't in it, nor the power armor station: it takes one of the range's empty frames
# and only says "No pieces equipped on Power Armor to modify".
BENCHES = {"chemistry station": ("000B6C", -1180, -270, 270), "cooking stove": ("000BB1", -1160, -130, 270),
           "Nuka-Mixer": ("000BB2", -1215, -430, 270), "robot workbench": ("000BB3", -1050, 780, 0)}
FAR = 40        # units from its mark, about half a step


def enemies(game):
    ours = game.form("GearTest.esp", KNIGHT)[:-3]
    return [a for a in game.actors() if a["loaded"] and not a["dead"] and a["id"].startswith(ours)]


def strayed(game):
    """How far each living enemy of the range is from its mark."""
    return {a["id"]: math.dist(*([game.number(f"{a['id']}.{where} {axis}") for axis in "xy"] for where in ("getstartingpos", "getpos"))) for a in enemies(game)}


@contextlib.contextmanager
def pushed(game, kit):
    one = game.form("GearTest.esp", KNIGHT)
    x = game.number(f"{one}.getpos x")
    game.run(f"{one}.setpos x {x + 120:.0f}", "!wait 0.5")
    try:
        yield
    finally:
        game.run(f"{one}.setpos x {x:.0f}", "!wait 0.5")


@check("range-marks", fault=pushed)
def marks(game, kit):
    before = strayed(game)
    if len(before) < 10:
        raise CantTell(f"only {len(before)} living enemies are loaded")
    ghoul = game.form("GearTest.esp", GHOUL)
    game.run(f"{ghoul}.kill", "!wait 30")        # it comes back after 20 seconds, and enemies used to walk off right after that
    after = strayed(game)
    if ghoul not in after:
        raise Wrong("The feral ghoul didn't come back within 30 seconds after it died.")
    off = {i: round(max(before.get(i, 0), after.get(i, 0))) for i in before | after}
    if far := {i: d for i, d in off.items() if d > FAR}:
        raise Wrong(f"{len(far)} of {len(off)} enemies left their mark: {', '.join(f'{i} by {d}' for i, d in far.items())} units.")
    return f"All {len(off)} enemies stand on their marks, at most {max(off.values())} units off, also 10 seconds after one came back to life."


def one_hit(shoot):
    """Stops after the first hit, not the first shot, because some shots miss."""
    def until(target, most):
        for _ in range(most):
            hits, dead = shoot(target, 1)
            if hits or dead:
                break
        return hits, dead
    return until


@check("range-knight-50", fault=replaced("shoot", one_hit))
def big_rifle(game, kit):
    game.hold(game.form(*BARRETT), game.form(*BMG), 50)
    hits, dead = game.shoot(up_close(game, KNIGHT), 6)
    body = [float(h["damage"]) for h in hits if h["part"] != "head"]
    if len(body) < len(hits) or not hits:
        raise CantTell(f"{len(body)} of {len(hits)} hits were to the body, {game.aimed} degrees off")
    if not dead or len(hits) != 2:
        raise Wrong(f"The Knight {'died' if dead else 'was still alive'} after {len(hits)} hits with .50 BMG, {statistics.median(body):.0f} damage each to the body. It should take 2.")
    return f"The Knight died after 2 hits with .50 BMG, {statistics.median(body):.0f} damage each to the body."


def open_menus(game):
    return set(game.state()["menus"]) - MENUS


@check("range-benches", fault=replaced("run", lambda run: lambda *commands: run(*(c for c in commands if "activate" not in c))),
       left="The power armor station, with a suit that has armor on it.")
def benches(game, kit):
    seen, menus = {}, set()
    for name, (bench, x, y, turn) in BENCHES.items():
        game.ready()
        # The console, because the game ignores a simulated short press of the activate key, here and at power armor.
        for away in (110, 80, 140):
            game.run(f"player.setpos x {x - away * math.sin(math.radians(turn)):.0f}", f"player.setpos y {y - away * math.cos(math.radians(turn)):.0f}",
                     f"player.setangle z {turn}", "player.setangle x 25", "!wait 1", f"{game.form('GearTest.esp', bench)}.activate player")
            for _ in range(8):
                game.run("!wait 1")
                if menus := open_menus(game):
                    break
            if menus:
                break
        seen[name] = ", ".join(sorted(menus))
        for _ in range(3):
            if not (left := open_menus(game)):
                break
            game.run(*(f'cgf "UI.CloseMenu" "{m}"' for m in sorted(left)), "!wait 3")
        else:
            raise CantTell(f"the menu of the {name} didn't close: {', '.join(sorted(left))}")
        game.run("!wait 3")     # getting up
    if closed := [name for name, menus in seen.items() if not menus]:
        raise Wrong(f"No menu opened at the {' and the '.join(closed)}.")
    return f"These open: {'; '.join(f'{name} ({menus})' for name, menus in seen.items())}."
