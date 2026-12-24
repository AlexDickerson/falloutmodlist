"""The killhouse floor plan. One module is 128 units, about 1.8 m; x runs east, y north.

The control room is at the west end, then a yard, the house, a second yard, and an outpost
behind a screen wall at the east end.
"""
M = 128
HALL = (52, 20)             # in modules; both even, because the hall is built from 2 x 2 tiles
ARRIVAL = (3.0, 10.0, 270)  # x, y, heading. Facing the buttons.

# Walls as (x0, y0, x1, y1, openings), openings as (kind, where it starts along the wall).
# "door" fills 2 modules and "double" 2; "half" fills 1. The opening is in the middle.
WALLS = [
    # control room, with a way out to either side of the house
    (4, 7, 4, 13, []),
    (0, 7, 4, 7, [("door", 1)]),
    (0, 13, 4, 13, [("door", 1)]),
    # outside of the house
    (10, 3, 10, 17, [("double", 9)]),
    (30, 3, 30, 17, [("double", 9)]),
    (10, 3, 30, 3, [("door", 11), ("door", 27)]),
    (10, 17, 30, 17, [("door", 19)]),
    # long corridor through the middle
    (10, 9, 30, 9, [("door", 13), ("door", 19), ("door", 27)]),
    (10, 11, 30, 11, [("door", 11), ("door", 17), ("door", 26)]),
    # south side: two rooms, the spotter's room with a hall behind it, and a back room
    (15, 3, 15, 9, [("door", 4)]),
    (22, 5, 22, 9, []),
    (22, 5, 26, 5, [("door", 23)]),
    (26, 3, 26, 9, [("double", 3)]),
    (18, 5, 20, 5, []),
    # north side: three rooms in a row
    (16, 11, 16, 17, [("door", 14)]),
    (23, 11, 23, 17, [("door", 12)]),
    (27, 14, 27, 17, []),
    # screen between the back yard and the outpost, with baffles behind its gaps
    (44, 0, 44, 20, [("double", 2), ("double", 16)]),
    (46, 1, 46, 5, []),
    (46, 15, 46, 19, []),
]
HOUSE_DOOR = (24, 5)        # the only door leaf: the way into the spotter's room

# Cover as (kind, x, y, quarter turns clockwise).
COVER = [
    # front yard
    ("jersey", 7, 4, 1), ("jersey", 7, 16, 1), ("jersey", 6.5, 9.2, 1), ("jersey", 8.5, 11, 1),
    # side yards
    ("jersey", 13, 1.2, 1), ("crate", 18, 2.2, 0), ("jersey", 23, 0.9, 1), ("vault", 29, 2.2, 0),
    ("jersey", 14, 18.8, 1), ("crate", 19, 17.9, 0), ("jersey", 24, 19.1, 1), ("vault", 29, 18.2, 0),
    # corridor, on alternating sides
    ("jersey", 16.5, 9.5, 1), ("jersey", 22, 10.5, 1), ("jersey", 25.2, 9.5, 1),
    # rooms on the south side
    ("jersey", 12.5, 6.8, 0), ("cabinet", 10.4, 8.3, 1), ("crate", 14.2, 3.7, 0),
    ("jersey", 17, 7, 0), ("crate", 20.6, 6.6, 0), ("vault", 16, 3.6, 0), ("crate", 21.3, 8.3, 0),
    ("vault", 25.3, 8.3, 0), ("crate", 22.6, 6.2, 0),
    ("jersey", 28, 6.2, 0), ("cabinet", 29.6, 4.2, 3), ("crate", 26.7, 8.2, 0),
    # rooms on the north side
    ("jersey", 13, 14, 0), ("crate", 10.6, 16.3, 0), ("vault", 15.2, 12, 0),
    ("jersey", 19.5, 13.2, 0), ("cabinet", 22.6, 16.2, 3), ("crate", 17, 16.2, 0), ("vault", 21.5, 11.7, 0),
    ("jersey", 25.3, 14.5, 0), ("crate", 29.3, 12, 0), ("cabinet", 29.6, 15.8, 3),
    # back yard
    ("jersey", 33, 9.5, 1), ("jersey", 36, 11.5, 1), ("jersey", 38, 5, 1), ("jersey", 38, 15, 1),
    ("vault", 41, 10, 0), ("crate", 41.5, 3, 0), ("crate", 41.5, 17, 0),
    # outpost
    ("jersey", 48, 7.5, 1), ("jersey", 48, 12.5, 1), ("crate", 49.5, 10, 0), ("vault", 50.5, 5, 0),
]

# Enemies as (room, x, y, heading). The house comes first; the last three hold the outpost.
SPOTS = [
    ("spotter's room", 24, 7.2, 180),
    ("south-west room", 11.8, 7.8, 180),
    ("south middle room", 17, 8.2, 180),
    ("north-west room", 12.8, 15.4, 180),
    ("north middle room", 20.4, 14.6, 180),
    ("north-east room", 28.4, 15.6, 180),
    ("corridor east end", 29, 10.4, 270),
    ("outpost south", 49, 7.5, 270),
    ("outpost middle", 50.6, 10, 270),
    ("outpost north", 49, 12.5, 270),
]
IN_HOUSE = 7
GROUPS = {
    "raider": ["EncRaider03", "EncRaider02", "EncRaider02", "EncRaider03", "EncRaider04", "EncRaider02",
               "EncRaider03", "EncRaider02", "EncRaider03", "EncRaider02"],
    "gunner": ["EncGunner02", "EncGunner01", "EncGunner01", "EncGunner02", "EncGunner03", "EncGunner01",
               "EncGunner02", "EncGunner01", "EncGunner02", "EncGunner01"],
}

# Open spots that enemies may use when they search.
WAYPOINTS = [(12, 5), (13.5, 7.8), (18.5, 7.8), (18.5, 3.9), (24, 3.9), (24, 6), (28, 7.4), (28, 4.2), (13, 10), (19, 10),
             (27.5, 10), (11.5, 13), (14.5, 15.5), (18, 15), (21.5, 15.5), (24.5, 12.5), (25, 16), (28.4, 13), (7, 7),
             (7, 13), (7, 1.5), (7, 18.5), (16, 1.5), (26, 1.5), (16, 18.5), (27, 18.5), (34, 5), (34, 15), (40, 7.5),
             (40, 12.5), (48.6, 3), (48.6, 17), (49.6, 11.4), (3, 8.4), (3, 11.6)]

# For the drawn floor plan only.
LABELS = [("Control room", 2, 12.3), ("Front yard", 7, 7), ("Corridor", 13, 9.7), ("Spotter", 24, 7.8), ("Back yard", 37, 8),
          ("Outpost", 49.3, 14.5), ("Door", 24, 4.4)]
