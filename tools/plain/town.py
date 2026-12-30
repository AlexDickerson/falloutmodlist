"""The downtown of a small town: the game's shops, gas station and diner, copied whole like the ruins.

Unlike the houses, these are not found by rule. DESIGNS names each one by a box on the game's map: the box's middle
and heading, how far it reaches in its own frame, and which of its sides goes to the street. Everything that stands
in the box comes along, signs included; a large building piece whose middle is outside it is a neighbor and stays.
"""
import math

import numpy as np

import ruins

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
DROP = ("greebs\\pw_",)   # reactor parts bolted to one of the fronts


def cut(known, refs, land, spec):
    """The group of one design, turned so that its box is square to the axes."""
    kind, (cx, cy), heading, (x1, y1, x2, y2), front, signs = spec
    turn = math.radians(heading)
    under = [land(cx + dx, cy + dy) for u in np.linspace(x1, x2, 7) for v in np.linspace(y1, y2, 7)
             for dx, dy in [ruins.turned(u, v, turn)]]
    ground = float(np.median(under))
    mu, mv = (x1 + x2) / 2, (y1 + y2) / 2
    got = []
    for r in refs:
        if math.dist(r[3][:2], (cx, cy)) > 6000 or any(d in r[2] for d in DROP):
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
    forms = {v["edid"]: form for form, v in known.items()}
    for n, (edid, u, v, z, h) in enumerate(signs, 1):
        got.append((n, forms[edid], known[forms[edid]]["model"].lower(), (u - mu, v - mv, ground + z),
                    (0.0, 0.0, math.radians(h)), 1.0))
    return {"kind": kind, "centre": (0.0, 0.0), "ground": ground, "half": ((x2 - x1) / 2, (y2 - y1) / 2),
            "front": math.radians(front), "axis": 0.0, "refs": got}


def library(esm, known, names=None):
    refs, _, land = ruins.read(esm, known, LEFT, doors=True)
    return {name: dict(cut(known, refs, land, DESIGNS[name]), name=name) for name in names or DESIGNS}
