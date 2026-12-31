"""The downtown of a small town: the game's shops, gas station and diner, copied whole like the ruins.

Unlike the houses, these are not found by rule. DESIGNS names each one by a box on the game's map: the box's middle
and heading, how far it reaches in its own frame, and which of its sides goes to the street. Everything that stands
in the box comes along, signs included; a large building piece whose middle is outside it is a neighbor and stays.
"""
import math
import random

import numpy as np

import greeble
import ruins
import windows

# name: (kind, box middle (x, y), box heading, (x1, y1, x2, y2) in the box's frame, front heading in it (degrees),
#        extra signs [(EditorID, x, y, height over the ground, heading in degrees)])
# kind: "shop" stands wall to wall along the main street, "gas" and "diner" on lots of their own.
DESIGNS = {
    # Concord's main street.
    "hardware": ("shop", (-58710, 70207), 310, (-930, -640, 40, 560), 180, []),
    "corner": ("shop", (-59461, 71004), 219, (-500, -600, 500, 260), 180, []),
    "tall": ("shop", (-59654, 70476), 40, (-430, -450, 430, 450), 180, []),
    # Shells with no name of their own get one from the game's signs.
    "coffee": ("shop", (-60240, 71073), 40, (-500, -560, 500, 150), 180, [("SignSlocumsJoe01", 160, -496, 300, 180)]),
    "clapboard": ("shop", (-60834, 72156), 220, (-500, -560, 500, 150), 180, []),
    "general": ("shop", (-61530, 72322), 40, (-500, -560, 500, 150), 180, [("SignFoodstuffs", 0, -515, 262, 0)]),
    # The two shells that are dressed above, as they are.
    "clapboard_grey": ("shop", (-60240, 71073), 40, (-500, -560, 500, 150), 180, []),
    "clapboard_dark": ("shop", (-61530, 72322), 40, (-500, -560, 500, 150), 180, []),
    "brick": ("shop", (-57572, 72260), 40, (-430, -640, 690, 360), 180, []),
    "cottage_red": ("shop", (-59926, 71645), 220, (-370, -320, 370, 260), 180, []),
    "cottage_brown": ("shop", (-61065, 71682), 40, (-370, -320, 370, 260), 180, []),
    "inn": ("shop", (-59255, 73839), 40, (-570, -650, 580, 420), 180, []),
    # The Drumlin Diner and the Red Rocket by Sanctuary.
    "diner": ("diner", (-50241, 54984), 337, (-520, -600, 780, 600), 270, []),
    "gas": ("gas", (-69232, 80304), 225, (-750, -1400, 1350, 1650), 180, []),
}
# Nothing of these comes along.
LEFT = ("landscape\\", "markers\\", "marker", "actors\\", "effects\\", "sky\\", "water\\", "workshop\\")
NEIGHBOR = 500          # a building piece this long whose middle is outside the box belongs to another building
LOW, HIGH = -300, 1600  # how far below and above the ground a piece may sit


# The shop fronts are shells made to stand against another building: behind, each is one flat wall. Every shell gets a
# back from the game's add-on pieces: (left, right, how far back the wall is, upper floors), in the shell's own frame.
# Shells not named here have a back of their own (the brick block has windows, a fire escape and a loading dock).
BACKS = {
    "bld02frontsidingacom03": (-448, 448, 0, 1),
    "bld03frontsidingacom03": (-458, 458, 128, 1),
    "bld03frontsidingacom02": (-384, 384, 384, 2),
    "bld01freebrickares01": (-320, 320, 192, 0),
    "bld02cornerbrickacom01": (-784, -16, 512, 1),
    "bld03freesidingares01rr01": (-500, 512, 320, 1),
}
STOREY, SILL = 256, 12          # a floor's height, and the lowest floor above a shell's origin
BACK_DOORS = ["PaintedWoodDoorD01NonOccluder", "PaintedWoodDoorWinD01", "workshop_IndMetalDoor01"]
BACK_LITTER = ["TrashCanMetal", "WoodCrate01", "WoodCrate02", "DebrisWoodPileSm01", "TrashEdge02"]


def window(rng, x, y, z):
    """One back window, clean, broken, covered in plywood or nailed up with boards."""
    kind = rng.choices(("clean", "broken", "plywood", "boards"), (35, 30, 15, 20))[0]
    if kind == "boards" and rng.random() < .5 or kind == "broken":
        glass = "Bld02AddWin01_Broken%d" % rng.randint(1, 3)
    elif kind == "plywood":
        glass = "Bld02AddWin01_Plywood%d" % rng.randint(1, 2)
    else:
        glass = "Bld02AddWin01"
    out = [(glass, x, y + 3, z, 0)]
    if kind == "boards":        # loose boards stood up against the wall: heading first, then tipped upright
        for up in rng.sample((-48, -6, 40), rng.choice((2, 3, 3))):
            tip = math.radians(rng.uniform(-14, 14))
            out.append((rng.choice(("LooseBoard01", "LooseBoard02", "LooseBoard04")), x + rng.uniform(-20, 20),
                        y + 8 + rng.uniform(0, 2), z + up, (math.pi / 2, 0.0, tip)))
    return out


def back(shell, spec, ground, seed):
    """The pieces on a shell's back: [(EditorID, x, y, z, heading or rotation)] in the shell's frame, z over its origin except for
    what stands on the ground. Upper floors get rows of windows; the ground floor a door with a frame, a window and
    some litter against the wall. `seed` (the design's name) swaps sides, leaves a window or the awning off and picks
    between the doors and litter, so that no two shops of a shell are alike."""
    x1, x2, y, upper = spec
    rng = random.Random(seed)
    middle, width = (x1 + x2) / 2, x2 - x1
    bays = [-width / 4, width / 4] if width >= 700 else [0]
    side = rng.choice((-1, 1))
    door, other = middle + side * width / 4, middle - side * width / 4
    floor = ground - shell[2]           # the ground, seen from the shell's origin
    windows = [(middle + bay, SILL + STOREY * k + 140) for k in range(1, upper + 1) for bay in bays]
    if len(windows) > 1 and rng.random() < .6:          # one window bricked up, or never there
        windows.pop(rng.randrange(len(windows)))
    out = [piece for x, z in windows + [(other, SILL + 140)] for piece in window(rng, x, y, z)]
    more = [(rng.choice(BACK_DOORS), door, y + 7, floor, 0),
            ("Bld01AddDoorFrame01", door, y, floor + 104, 180),
            ("BldgAddOnWallAC01", middle + rng.uniform(-40, 40), y + 13 - 26, SILL + rng.choice((40, 200)), 180)]
    if rng.random() < .5:
        more.append(("BldAwning02", door, y + 5, floor + 250, 180))
    first, second = rng.sample(BACK_LITTER, 2)
    more += [(first, door - side * 115, y + 50, floor, rng.randrange(360)),
             (second, other + rng.randrange(-90, 90), y + 70, floor, rng.randrange(360))]
    return out + more


def cut(known, refs, land, spec, name=""):
    """The group of one design, turned so that its box is square to the axes."""
    kind, (cx, cy), heading, (x1, y1, x2, y2), front, signs = spec
    turn = math.radians(heading)
    under = [land(cx + dx, cy + dy) for u in np.linspace(x1, x2, 7) for v in np.linspace(y1, y2, 7)
             for dx, dy in [ruins.turned(u, v, turn)]]
    ground = float(np.median(under))
    mu, mv = (x1 + x2) / 2, (y1 + y2) / 2
    got = []
    for r in refs:
        if math.dist(r[3][:2], (cx, cy)) > 6000:
            continue
        b = ruins.box(known[r[1]], r)
        u, v = ruins.turned((b[0] + b[3]) / 2 - cx, (b[1] + b[4]) / 2 - cy, -turn)
        inside = x1 <= u <= x2 and y1 <= v <= y2
        large = r[2].startswith(("architecture\\", "scol\\")) and max(b[3] - b[0], b[4] - b[1]) >= NEIGHBOR
        if large and not inside or not inside or not LOW < r[3][2] - ground < HIGH:
            continue
        pu, pv = ruins.turned(r[3][0] - cx, r[3][1] - cy, -turn)
        got.append((r[0], r[1], r[2], (pu - mu, pv - mv, r[3][2]), tuple(ruins.turned_rotation(r[4], -turn)), r[5]))
    got = [r for r in got if not ruins.floats(known, r, got, ground)]
    # The plutonium well pump of the brick block does not come along with the building: a street of copies would
    # have one each. greeble.py hangs at most one in a town; the parts are kept relative to the foot's wall.
    pump = [(known[r[1]]["edid"], (r[3][0] - greeble.PUMP_WALL[0], r[3][1] - greeble.PUMP_WALL[1], r[3][2] - ground),
             r[4]) for r in got if known[r[1]]["edid"].startswith("PW_")]
    got = [r for r in got if not known[r[1]]["edid"].startswith("PW_")]
    forms = {v["edid"]: form for form, v in known.items()}
    n = 0xFF000000          # ids of added pieces: no form of the game's own
    for edid, u, v, z, h in signs:
        n += 1
        got.append((n, forms[edid], known[forms[edid]]["model"].lower(), (u - mu, v - mv, ground + z),
                    (0.0, 0.0, math.radians(h)), 1.0))
    for shell in [r for r in got if r[2].rsplit("\\", 1)[-1][:-4] in BACKS]:
        u, v, z = shell[3]
        left, right, back_wall, _ = BACKS[shell[2].rsplit("\\", 1)[-1][:-4]]
        # The shell's back was open to the building behind it: indoor things that reach past the wall added there
        # would hang outside it.
        def outside(r):
            b = ruins.box(known[r[1]], r)
            return (not r[2].startswith(("architecture\\", "scol\\")) and known[r[1]]["type"] != "DOOR"
                    and b[2] - ground > 60 and b[3] > u + left and b[0] < u + right and b[4] > v + back_wall + 4)
        got = [r for r in got if r[0] >= 0xFF000000 or not outside(r)]
        for edid, x, y, up, h in back(shell[3], BACKS[shell[2].rsplit("\\", 1)[-1][:-4]], ground, name):
            n += 1
            got.append((n, forms[edid], known[forms[edid]]["model"].lower(), (u + x, v + y, z + up),
                        h if isinstance(h, tuple) else (0.0, 0.0, math.radians(h)), 1.0))
    return {"kind": kind, "centre": (0.0, 0.0), "ground": ground, "half": ((x2 - x1) / 2, (y2 - y1) / 2),
            "front": math.radians(front), "axis": 0.0, "refs": got, "pump": pump}


def library(esm, known, names=None):
    refs, _, land = ruins.read(esm, known, LEFT, doors=True)
    plain_window = next(v for v in known.values() if v["edid"] == "Bld02AddWin01")
    for n, name in enumerate(windows.KINDS):     # our own statics, beside the game's
        known[0xFE000001 + n] = {"edid": name, "type": "STAT", "model": windows.path(name),
                                 "bounds": plain_window["bounds"], "new": True}
    return {name: dict(cut(known, refs, land, DESIGNS[name], name), name=name) for name in names or DESIGNS}
