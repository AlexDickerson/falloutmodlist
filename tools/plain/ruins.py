"""Ruins for the test plain: whole groups of pieces copied from the game's own map, placed by the seed.

A library is found by rule, with nobody choosing places: groups of touching building pieces that are mostly
house, shack or small town parts, small enough to stand alone, on level ground in the game. Everything that
belongs to a group comes along (debris, furniture), so a ruin looks the way the game's artists dressed it.
The ground under each copy is leveled and cleared of grass.
"""
import math
import random
import struct

import numpy as np

from esm import CELL, STEP, fields, heights, world

DELETED, DISABLED = 0x20, 0x800
# Model folders under Architecture\ that make a house or shack, as against a city block.
HOMES = ("residential\\", "shacks\\", "buildings\\housekit\\", "buildings\\smalltown\\", "buildings\\residential\\")
# Never brought along: the land's own things (the plain has its own), and things that need their quests.
LEFT = ("landscape\\", "markers\\", "marker", "actors\\", "effects\\", "sky\\", "water\\", "setdressing\\signage\\")
# Posed by ragdoll data in world coordinates: moved, they stand or hang in the air. Left out of the copies only,
# so that the groups and their order stay the same.
POSED = "setdressing\\skeletons\\"
# A group is only chosen if this much of it is house pieces. Under it, it is a piece of something industrial.
HOUSE = .75
TYPES = ("STAT", "SCOL", "MSTT", "FURN", "DOOR")
LINK = 384              # building pieces closer than this belong together
PIECES = (8, 250)       # building pieces in a group
SIDE = (400, 2800)      # length of its longer side
LEVEL = 96              # most the game's ground may rise or fall under it
MARGIN = 200            # what stands this close around it comes along
SUNK = 600              # deepest a group's foundations may reach under its ground
STILTS = 80             # a dock's skirt this high above the ground: a house standing on posts over water
SEATS = ("chair", "stool", "couch", "sofa", "table", "bench")
BLEND = 900             # how far the leveled pad takes to meet the hills


def read(esm, known, left=LEFT, doors=False):
    """The game's map: its standing references, road piece positions and ground height. `left` names model folders
    not taken; load doors are only taken with `doors` (a copy of one is an ordinary closed door)."""
    lands, cells, placed, disabled = {}, {}, [], {}
    for sig, form, flags, at, size, cell in world(esm):
        if sig == b"CELL":
            d = dict(fields(esm.data(flags, at, size)))
            if b"XCLC" in d and not flags & 0x400:
                cells[form] = struct.unpack_from("<ii", d[b"XCLC"])
        elif sig == b"LAND" and cell in cells:
            lands[cells[cell]] = (flags, at, size)
        elif sig == b"REFR":
            d = dict(fields(esm.data(flags, at, size)))
            disabled[form] = bool(flags & DISABLED)
            placed.append((form, flags, d))

    refs, roads = [], []    # refs: (form, base form, model, position, rotation, scale); roads: (x, y)
    for form, flags, d in placed:
        base_form = struct.unpack("<I", d[b"NAME"])[0]
        base = known.get(base_form)
        if not base or base["type"] not in TYPES or not base["model"] or flags & DELETED or b"XTEL" in d and not doors:
            continue
        off = flags & DISABLED
        if b"XESP" in d:
            parent, how = struct.unpack_from("<II", d[b"XESP"])
            off = disabled.get(parent, False) != bool(how & 1)
        model = base["model"].lower()
        if model.startswith("landscape\\roads\\") and not off:
            roads.append(struct.unpack_from("<2f", d[b"DATA"]))
        if off or model.startswith(left):
            continue
        scale = struct.unpack("<f", d[b"XSCL"])[0] if b"XSCL" in d else 1.0
        refs.append((form, base_form, model, struct.unpack_from("<3f", d[b"DATA"]),
                     struct.unpack_from("<3f", d[b"DATA"], 12), scale))

    decoded = {}

    def land(x, y):
        key = int(x // CELL), int(y // CELL)
        if key not in lands:
            return None
        if key not in decoded:
            decoded[key] = heights(dict(fields(esm.data(*lands[key])))[b"VHGT"])
        return decoded[key][int((y % CELL) // STEP)][int((x % CELL) // STEP)]

    return refs, roads, land


def library(esm, known, flat=LEVEL):
    """Groups that pass the rules: {"centre": (x, y), "ground": z, "half": (w, h), "refs": [...]}."""
    refs, roads, land = read(esm, known)

    pieces = [r for r in refs if r[2].startswith("architecture\\")]
    grid = {}
    for n, r in enumerate(pieces):
        grid.setdefault((int(r[3][0] // LINK), int(r[3][1] // LINK)), []).append(n)
    parent = list(range(len(pieces)))

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for (i, j), here in grid.items():
        near = [m for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1) for m in grid.get((a, b), [])]
        for n in here:
            for m in near:
                if m > n and math.dist(pieces[n][3][:2], pieces[m][3][:2]) < LINK:
                    parent[root(m)] = root(n)
    groups = {}
    for n in range(len(pieces)):
        groups.setdefault(root(n), []).append(pieces[n])

    every = {}
    for r in refs:
        every.setdefault((int(r[3][0] // CELL), int(r[3][1] // CELL)), []).append(r)
    out, built = [], []      # built: each kept group's own building pieces
    for group in groups.values():
        if not PIECES[0] <= len(group) <= PIECES[1]:
            continue
        if sum(r[2][len("architecture\\"):].startswith(HOMES) for r in group) < .6 * len(group):
            continue
        xs, ys = [r[3][0] for r in group], [r[3][1] for r in group]
        low, high = (min(xs), min(ys)), (max(xs), max(ys))
        if not SIDE[0] <= max(high[0] - low[0], high[1] - low[1]) <= SIDE[1]:
            continue
        under = [land(x, y) for x in np.arange(low[0], high[0] + 1, STEP) for y in np.arange(low[1], high[1] + 1, STEP)]
        if None in under or max(under) - min(under) > flat:
            continue
        base = float(np.median(under))
        # On the ground, not up on something or sunk under it.
        bottom = min(r[3][2] + known[r[1]]["bounds"][2] * r[5] for r in group)
        if not -SUNK < bottom - base < 100:
            continue
        low, high = (low[0] - MARGIN, low[1] - MARGIN), (high[0] + MARGIN, high[1] + MARGIN)
        along = [r for i in range(int(low[0] // CELL), int(high[0] // CELL) + 1)
                 for j in range(int(low[1] // CELL), int(high[1] // CELL) + 1) for r in every.get((i, j), [])
                 if low[0] <= r[3][0] <= high[0] and low[1] <= r[3][1] <= high[1] and -300 < r[3][2] - base < 1200]
        # A group that another house piece runs into is part of a bigger building, cut open.
        taken = {r[0] for r in along}
        inside_boxes = [box(known[r[1]], r) for r in along if r[2].startswith("architecture\\")]
        cut = any(r[0] not in taken and "rubble" not in r[2] and r[2][len("architecture\\"):].startswith(HOMES)
                  and any(overlap(box(known[r[1]], r), b) for b in inside_boxes)
                  for r in pieces if math.dist(r[3][:2], group[0][3][:2]) < 6000)
        share = sum(r[2][len("architecture\\"):].startswith(HOMES) for r in group) / len(group)
        # "axis": the heading most walls run along, to within a quarter turn.
        axis = math.atan2(sum(math.sin(4 * r[4][2]) for r in group), sum(math.cos(4 * r[4][2]) for r in group)) / 4
        top = max(box(known[r[1]], r)[5] for r in group) - base
        built.append(group)
        stilts = any("deckkbasedock" in r[2] and box(known[r[1]], r)[2] - base > STILTS for r in group)
        out.append({"axis": axis, "top": top, "stilts": stilts, "kinds": [r[2][len("architecture\\"):] for r in group], "skip": cut or share < HOUSE, "centre": ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2), "ground": base,
                    "half": ((high[0] - low[0]) / 2, (high[1] - low[1]) / 2), "refs": along})
    # "front": the heading from a group's middle to the nearest road piece in the game, if one is close.
    road = np.array(roads)
    for g in out:
        away = np.hypot(*(road - g["centre"]).T)
        near = road[int(away.argmin())] - g["centre"]
        g["front"] = math.atan2(near[0], near[1]) if away.min() < 2500 else None
    # A porch says where the front is better than the nearest road does.
    for g, parts in zip(out, built):
        porch = porch_heading(parts)
        if porch is not None:
            g["front"] = porch
    out.sort(key=lambda g: g["refs"][0][0])          # one order, whatever the dictionaries did
    for g in out:           # after the sort, so that leaving something out does not reshuffle the houses
        g["refs"] = [r for r in g["refs"] if not floats(known, r, g["refs"], g["ground"])]
    return out


def floats(known, ref, along, ground):
    """Whether a seat or table hangs in the air: it stood on a floor that did not come along."""
    if ref[2].startswith("architecture\\") or not any(w in ref[2].rsplit("\\", 1)[-1] for w in SEATS):
        return False
    b = box(known[ref[1]], ref)
    if b[2] - ground < 60:
        return False
    x, y = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
    for other in along:
        if other is not ref:
            c = box(known[other[1]], other)
            if c[0] <= x <= c[3] and c[1] <= y <= c[4] and abs(c[5] - b[2]) < 60:
                return False
    return True


def porch_heading(parts):
    """The heading from a house's middle to its porch (roofed pieces first, else its decks), if it stands clearly
    to one side."""
    middle = [sum(r[3][i] for r in parts) / len(parts) for i in (0, 1)]
    for word in ("deckkroof", "deck"):
        found = [r for r in parts if word in r[2]]
        if len(found) >= 4:
            dx, dy = (sum(r[3][i] for r in found) / len(found) - middle[i] for i in (0, 1))
            if math.hypot(dx, dy) > 150:
                return math.atan2(dx, dy)
    return None


def box(base, ref):
    """(x1, y1, z1, x2, y2, z2) around a placed piece, from its object bounds, heading and scale."""
    b, (x, y, z), heading, scale = base["bounds"], ref[3], ref[4][2], ref[5]
    corners = [turned(u * scale, v * scale, heading) for u in (b[0], b[3]) for v in (b[1], b[4])]
    return (x + min(c[0] for c in corners), y + min(c[1] for c in corners), z + b[2] * scale,
            x + max(c[0] for c in corners), y + max(c[1] for c in corners), z + b[5] * scale)


def overlap(a, b, by=16):
    """Whether two boxes run into each other by more than `by` units on every axis."""
    return all(a[i] < b[i + 3] - by and b[i] < a[i + 3] - by for i in range(3))


def choose(groups, seed, count, reach, start, prefer=None):
    """(group, x, y, turn) for `count` different groups inside `reach` of the middle, apart from each other and
    from the start point, the first one in easy sight of it."""
    rng = random.Random(seed + 7)
    chosen = []
    order = rng.sample(groups, len(groups))
    if prefer:          # groups mostly built of this folder's pieces come first
        order.sort(key=lambda g: sum(k.startswith(prefer) for k in g["kinds"]) <= len(g["kinds"]) / 2)
    for group in order:
        if len(chosen) == count:
            break
        if group["skip"]:
            continue
        radius = math.hypot(*group["half"])
        for _ in range(200):
            if chosen:
                x, y = rng.uniform(-reach, reach), rng.uniform(-reach, reach)
            else:
                angle, away = rng.uniform(0, 2 * math.pi), rng.uniform(2500, 4000) + radius
                x, y = start[0] + away * math.sin(angle), start[1] + away * math.cos(angle)
            if math.dist((x, y), start) > radius + 1500 and max(abs(x), abs(y)) < reach and all(
                    math.dist((x, y), (cx, cy)) > radius + math.hypot(*other["half"]) + 2 * BLEND
                    for other, cx, cy, _ in chosen):
                chosen.append((group, x, y, rng.uniform(0, 2 * math.pi)))
                break
    return chosen


def turned(x, y, angle):
    """(x, y) turned clockwise seen from above, the way the game counts a heading."""
    return x * math.cos(angle) + y * math.sin(angle), -x * math.sin(angle) + y * math.cos(angle)


def turned_rotation(rot, angle):
    """A reference's rotation after turning it clockwise by `angle` about the world's up axis.

    The game applies the three angles Z first, then Y, then X (all clockwise), so adding to Z only works for a
    reference that stands upright.
    """
    def about(axis, a):
        c, s = math.cos(a), math.sin(a)
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        m = np.eye(3)
        m[i, i] = m[j, j] = c
        m[i, j], m[j, i] = s, -s                   # clockwise
        return m

    m = about(2, angle) @ about(0, rot[0]) @ about(1, rot[1]) @ about(2, rot[2])
    sy = max(-1.0, min(1.0, -m[0, 2]))
    if abs(sy) > .9999:                            # X and Z turn the same way here: put it all on Z
        x, y, z = 0.0, math.asin(sy), math.atan2(-m[1, 0], m[1, 1])
    else:
        x, y, z = math.atan2(m[1, 2], m[2, 2]), math.asin(sy), math.atan2(m[0, 1], m[0, 0])
    return [round(v % (2 * math.pi), 4) for v in (x, y, z)]


def inside(xs, ys, group, x, y, turn):
    """How far each point is outside the group's turned footprint; 0 inside."""
    u, v = (xs - x) * math.cos(turn) - (ys - y) * math.sin(turn), (xs - x) * math.sin(turn) + (ys - y) * math.cos(turn)
    return np.hypot(np.maximum(np.abs(u) - group["half"][0], 0), np.maximum(np.abs(v) - group["half"][1], 0))


def level(h, origin, spots):
    """Flatten the near heights under each ruin, meeting the hills over BLEND units. Returns the pad heights."""
    xs, ys = np.meshgrid(origin[0] + STEP * np.arange(h.shape[1]), origin[1] + STEP * np.arange(h.shape[0]))
    pads = []
    for group, x, y, turn in spots:
        away = inside(xs, ys, group, x, y, turn)
        pad = float(np.median(h[away == 0]))
        t = np.clip(away / BLEND, 0, 1)
        h[:] = np.round(pad + (h - pad) * (t * t * (3 - 2 * t)))
        pads.append(pad)
    return pads


def placed(spots, pads):
    """Refs of every chosen group, moved and turned onto its pad. Their ids name the game's reference, so the
    plugin takes over its color and light settings. They are not marked "far": as persistent full-LOD references, house walls
    away from the arrival did not draw."""
    out = []
    for (group, x, y, turn), pad in zip(spots, pads):
        for form, base, model, pos, rot, scale in group["refs"]:
            if model.startswith(POSED):
                continue
            dx, dy = turned(pos[0] - group["centre"][0], pos[1] - group["centre"][1], turn)
            out.append({"id": "o:%08X" % form, "base": "%08X" % base,
                        "pos": [round(x + dx, 1), round(y + dy, 1), round(pad + pos[2] - group["ground"], 1)],
                        "rot": turned_rotation(rot, turn),
                        "scale": round(scale, 3), "source": "ruin"})
    return out
