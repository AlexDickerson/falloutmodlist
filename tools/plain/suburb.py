"""The suburb: one straight street of the game's rural road pieces, the game's houses on lots along both sides,
each turned so the side that met a road in the game meets this one, with poles, lamps and wrecked cars.
"""
import math
import random

import numpy as np


SITE = {"id": "Suburb", "name": "Test Suburb", "worldspace": "IronManSuburb"}
HOUSES = 8
FLATNESS = 256          # the game's ground under a house may vary this much; more houses pass than for the plain
SEGMENT = 1024          # length of a road piece
COUNT = 12              # pieces in the street
HALF = COUNT * SEGMENT / 2
ROAD = 376              # half width of the road
DECK = 20               # height of the road pieces' origin: their asphalt dips to about 14 below it, and flat ground would show through
SETBACK = 250           # road edge to a house's lot
FLAT = 3500             # ground is level this far either side of the street, then meets the hills
MEET = 2000
ARRIVAL, HEADING = (-HALF - 300, 0.0), math.pi / 2        # at the west end, looking along the street

PIECES = ["RuralRoad1Way01", "RuralRoad1Way02", "RuralRoad1Way03", "RuralRoad1Way04"]
ENDS = ["RuralRoadEnd02", "RuralRoadEnd01"]                # west end, east end
# Where painted roads meet. The junctions' middle is their origin; the through road runs along their own x.
TEE, CROSSING, SHORT = "RuralRoad3Way01", "RuralRoad4Way01", "RuralRoad1WayShort01"
# The corner: a quarter circle of BEND units; its two ways' middle lines cross at BEND_CORNER from its origin.
BEND_PIECE, BEND, BEND_CORNER = "RuralRoadCurveSharpL01", 640, (128, -256)
TALLEST = 1000          # a suburb house reaches no higher above its ground
CITY = "buildings\\bldgbrick"                               # the city's brick blocks
CARS = ["Sedan01_Static", "Sedan03_Static", "Sedan04_Static", "StationWagon01A_Static", "CarCoupe01_Static",
        "CarCoupe03_Static", "TruckHulkStatic"]
POLE, LAMP = "TPSet_Tall_TwoWay_02", "StreetLamp01"


# Judged once per design from pictures of its four sides, by the FORM of the group's first reference. FRONTS: the
# side that goes to the street, as a heading in the group's own frame, in degrees. BROKEN: designs that stand
# wrong. Designs not listed go by their porch or the game's road (ruins.library).
FRONTS = {
    0x0001B28B: 315,
    0x0003D3C7: 21,
    0x0008CC8B: 269,
    0x000922DE: 180,
    0x00097C0E: 0,
    0x000B0D62: 23,
    0x000B97F3: 227,
    0x000C91A4: 88,
    0x000EDEFF: 59,
    0x0021745D: 91,
    0x001883AF: 315,
    0x00189127: 189,
    0x001B49C6: 64,
    0x001B5B96: 185,
    0x001BBBD1: 225,
    0x001BDEF6: 186,
    0x001BE00E: 181,
    0x001C1C01: 142,
    0x001C4B5A: 70,
    0x001E5FF8: 257,
    0x001F985E: 73,
    0x001FEF81: 309,
    0x00209852: 245,
    0x0021745A: 90,
    0x0022DB97: 179,
    0x0022F51C: 172,
    0x00238A54: 170,
    0x00238A5C: 61,
    0x00238A5E: 193,
    0x0023F369: 303,
    0x002406AE: 90,
}
BROKEN = {
    0x0010C2DC: "a collapsed roof on stilts over a heap, no walls",
    0x001C4AAD: "a tractor shed between gate posts, no house",
}


def front(group):
    """The heading of the side of a house that faces its street, or None."""
    judged = FRONTS.get(group["refs"][0][0])
    return group["front"] if judged is None else math.radians(judged)


def house(group):
    """Whether a group of the library may stand in a suburb: a home, not mostly shack, not a city block."""
    return (group["refs"][0][0] not in BROKEN and not group["skip"] and not group["stilts"] and group["top"] <= TALLEST
            and not any(k.startswith(CITY) for k in group["kinds"])
            and sum(k.startswith("shacks\\") for k in group["kinds"]) <= len(group["kinds"]) / 2)


def flatten(h, origin, step):
    """Level the ground along the street."""
    xs, ys = np.meshgrid(origin[0] + step * np.arange(h.shape[1]), origin[1] + step * np.arange(h.shape[0]))
    away = np.hypot(np.maximum(np.abs(xs) - HALF - 1500, 0), np.maximum(np.abs(ys) - FLAT, 0))
    t = np.clip(away / MEET, 0, 1)
    h[:] = np.round(h * (t * t * (3 - 2 * t)))


def lots(groups, seed, count):
    """(group, x, y, turn) for up to `count` different houses, filling both sides from the west."""
    rng = random.Random(seed + 17)
    homes = [g for g in groups if house(g)]
    cursor = {1: -HALF + 600, -1: -HALF + 900}
    out = []
    for group in rng.sample(homes, len(homes)):
        if len(out) == count:
            break
        side = min(cursor, key=cursor.get)
        # A house north of the street looks south (heading pi), one south of it north (0).
        want = math.pi if side > 0 else 0.0
        side_out = front(group)
        turn = want - side_out if side_out is not None else rng.randrange(4) * math.pi / 2
        # Square the walls with the street.
        quarter = math.pi / 2
        turn = round((turn + group["axis"]) / quarter) * quarter - group["axis"]
        c, s = abs(math.cos(turn)), abs(math.sin(turn))
        wide = group["half"][0] * c + group["half"][1] * s          # half extent along the street
        deep = group["half"][0] * s + group["half"][1] * c
        if cursor[side] + 2 * wide > HALF:
            continue
        out.append((group, cursor[side] + wide, side * (ROAD + SETBACK + deep), turn % (2 * math.pi)))
        cursor[side] += 2 * wide + rng.uniform(150, 600)
    return out


def street(seed, forms):
    """Refs of the road, the poles and lamps beside it and the wrecks on it, on level ground at height 0."""
    rng = random.Random(seed + 19)
    out = []

    def put(name, x, y, z, heading):
        out.append({"id": "s:%d" % len(out), "base": forms[name], "pos": [round(x, 1), round(y, 1), z],
                    "rot": [0.0, 0.0, round(heading % (2 * math.pi), 4)], "scale": 1.0, "source": "street"})

    for n in range(COUNT):
        put(rng.choice(PIECES), -HALF + SEGMENT * (n + .5), 0.0, DECK, 0.0)
    put(ENDS[0], -HALF, 0.0, DECK, 0.0)
    put(ENDS[1], HALF, 0.0, DECK, 0.0)
    x = -HALF + 300
    while x < HALF:
        put(POLE, x, ROAD + 90, 0.0, 0.0)
        x += 1536
    x = -HALF + 1100
    while x < HALF:
        put(LAMP, x, -ROAD - 90, 0.0, math.pi)     # its arm reaches toward local -y: turn it over the road
        x += 2560
    x = -HALF + rng.uniform(900, 1800)
    while x < HALF - 400:
        lane = rng.choice((-1, 1))
        put(rng.choice(CARS), x, lane * rng.uniform(150, 260), DECK,
            (0.0 if lane < 0 else math.pi) + rng.gauss(0, .15))
        x += rng.uniform(1200, 2800)
    return out


def names():
    return PIECES + ENDS + CARS + [POLE, LAMP, TEE, CROSSING, SHORT, BEND_PIECE]


def road_mask(xs, ys):
    """1 where the road lies, fading out over its shoulders."""
    away = np.hypot(np.maximum(np.abs(xs) - HALF - 450, 0), np.maximum(np.abs(ys) - ROAD - 40, 0))
    return np.clip(1 - away / 120, 0, 1)


