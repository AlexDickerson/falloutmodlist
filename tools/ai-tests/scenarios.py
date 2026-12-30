"""The enemy AI tests. Each scenario says what happens in the killhouse and what the enemies must do.

python scenarios.py --out plan.txt [--only shout,search] [--repeat 5] [--group gunners] [--copies 4]

Places are in the modules of tools/killhouse/layout.py: x runs east, y north, one is 128 units (1.8 m).
"""
import argparse
import math
import os
import sys
from dataclasses import dataclass
from typing import Callable

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "killhouse"))
from layout import ARRIVAL, IN_HOUSE, M, SPOTS, WALLS  # noqa: E402

METER = 70.0
RUN_SPEED = 250                                         # units per second
GROUPS = {"raiders": (0x822, 0x805), "gunners": (0x824, 0x80F)}     # button, first enemy
CORRIDOR = 6                                            # looks down the corridor from its east end
SENTRY = 7                                              # the outpost's south one, 5.4 m from the middle one, who sees it
OUTPOST_REST = (8, 9)                                   # the others there
SPOTTER = 0                                             # who stands where: the order of layout.SPOTS
CONTROL_ROOM = (0, 7, 4, 13)
STARTERS = [("SKKFastStartNewGame.esp", 0x1ED3), ("IronManQuickStart.esp", 0x800)]     # quests that take over a new game
HOUSE_EXITS = {"front": (10, 9, 10, 11), "south-west": (11, 3, 13, 3), "south-east": (27, 3, 29, 3), "north": (19, 17, 21, 17),
               "back": (30, 9, 30, 11)}                 # as layout.WALLS has them
ROOMS = {"control": (2, 10), "south-west": (12.6, 5.9), "north-west": (13.1, 14.2), "middle": (19.2, 10), "north": (19.4, 14),     # their middles
         "east corridor": (23.6, 10), "spotter's": (24, 6.9), "north-east": (26.5, 14)}
HOUSE_END = 30                                          # x of the back wall
SCREEN = 44                                             # x of the wall in front of the outpost
DOORWAYS = {"south": (7, 1), "north": (13, -1)}         # y, and which way is in; both between x 1 and x 3


# ---------------------------------------------------------------- steps
def place(x, y, heading):
    return f"place {x * M:.0f} {y * M:.0f} 0 {heading}"


def move(*points):
    return [f"move {x * M:.0f} {y * M:.0f} 0 {RUN_SPEED}" for x, y in points]


def disarm(who):
    return "console {%d}.removeallitems" % who          # filled in by plan()


# ---------------------------------------------------------------- checks: (passed, what was seen)
def nobody_reacts(run):
    who = [e for e in run.enemies if run.joined(e) is not None]
    return not who, f"{len(who)} entered combat" + (f": {run.names(who)}" if who else "")


def gunshot_draws(run):
    shot = run.step("noise")
    who = [e for e in run.enemies if run.joined(e, shot) is not None]
    return bool(who), f"{len(who)} entered combat within {run.length - shot:.0f} s"


def shout_draws(run):
    """Somebody else in the house joins within 10 s of the first shout, before anyone has fired."""
    shouts = run.events("shout", SPOTTER)
    if not shouts:
        return False, "the spotter never shouted"
    first = shouts[0].time
    early = [e for e in run.house if e != SPOTTER and (run.joined(e) or 1e9) < first]
    if early:
        return False, f"{run.names(early)} joined before the shout"
    joined = sorted((run.joined(e), e) for e in run.house if e != SPOTTER and run.joined(e) is not None)
    if not joined or joined[0][0] > first + 10:
        return False, "nobody else joined within 10 s of the shout"
    fired = run.first_shot()
    if fired is not None and fired < joined[0][0]:
        return False, f"the first to join did so after a shot, {joined[0][0] - first:.1f} s after the shout"
    return True, f"{len(joined)} joined, the first after {joined[0][0] - first:.1f} s"


def outpost_stays_out(run):
    who = [e for e in run.outpost if (run.joined(e) or 1e9) < run.length]
    return not who, f"{len(who)} of the outpost joined"


def spotter_dies_silent(run):
    """Whether the scenario worked: killed before it could shout."""
    return not run.events("shout", SPOTTER) and run.died(SPOTTER) is not None


def somebody_fights(run):
    """Whether the scenario worked: the player was noticed."""
    return any(run.joined(e) is not None for e in run.house)


def nobody_learns(run):
    """The others may hear the spotter fall or find the body, a few seconds later. Before that they have no way to know."""
    known = min((e.time for e in run.log if e.kind in ("fell", "body")), default=run.length)
    who = [e for e in run.enemies if e != SPOTTER and run.joined(e) is not None]
    early = [e for e in who if run.joined(e) < known]
    if early:
        return False, f"{len(early)} entered combat before they could know: {run.names(early)}"
    return True, "nobody else entered combat" if not who else f"{len(who)} entered combat after they heard the fall or found the body"


def enter_control_room(run):
    who = [e for e in run.enemies if run.inside(e, CONTROL_ROOM)]
    return bool(who), f"{len(who)} went in"


def use_both_doorways(run):
    """Each enemy counts once, where it first came in: one that steps out and back again hasn't come from the other side."""
    used = dict.fromkeys(DOORWAYS, 0)
    for e in run.enemies:
        times = {name: run.enters(e, y, (1, 3), inward) for name, (y, inward) in DOORWAYS.items()}
        times = {name: t for name, t in times.items() if t is not None}
        if times:
            used[min(times, key=times.get)] += 1
    return all(used.values()), ", ".join(f"{n} came in through the {name} one" for name, n in used.items())


def keep_searching(run):
    """75 s after the player is gone someone is still in combat, and they moved in the last 30 s before that."""
    gone = run.step("vanish")
    until = gone + 75
    fighting = [e for e in run.enemies if run.in_combat_at(e, until)]
    moved = sum(run.distance(e, until - 30, until) for e in fighting) / METER
    last = max((run.last_combat(e) for e in run.enemies), default=0)
    seen = f"{len(fighting)} still searching after 75 s, walked {moved:.0f} m in the last 30 s"
    return bool(fighting) and moved >= 5, seen if fighting else f"the last one gave up {max(0, last - gone):.0f} s after losing the player"


def left_at(run):
    """When the player is gone: taken away, or in the hiding place at the end of their way."""
    if any(text == "vanish" for _, text in run.steps):
        return run.step("vanish")
    end = run.player[-1][1:]
    return next(t for i, (t, *_) in enumerate(run.player) if all(math.dist(at, end) < 0.5 * METER for _, *at in run.player[i:]))


def check_rooms(run):
    """Someone comes within 2.4 m of the middle of at least 6 of the 8 small rooms in the 90 s after the player is gone.
    Whoever is there already doesn't count."""
    gone = left_at(run)
    seen = {}
    for name, (x, y) in ROOMS.items():
        near = lambda row: math.dist(row[1:3], (x * M, y * M)) < 2.4 * METER  # noqa: B023, E731
        times = [b[0] for e in run.enemies for a, b in zip(run.rows[e], run.rows[e][1:]) if gone < b[0] <= gone + 90 and near(b) and not near(a)]
        if times:
            seen[name] = min(times) - gone
    return len(seen) >= 6, f"{len(seen)} of {len(ROOMS)}: " + ", ".join(f"{n} {t:.0f} s" for n, t in sorted(seen.items(), key=lambda i: i[1]))


def body_found(run):
    """When somebody noticed the body, by the plugin's log, or None."""
    return min((e.time for e in run.log if e.kind == "body"), default=None)


def body_noticed(run):
    found = body_found(run)
    after = None if found is None else found - run.died(SENTRY)
    return after is not None and after <= 30, "nobody noticed" if after is None else f"noticed after {after:.0f} s"


def body_alarms(run):
    """Everybody left at the outpost is in combat within 10 s of somebody noticing the body. The house is too far away."""
    found = body_found(run)
    if found is None:
        return False, "nobody noticed"
    joined = [t - found for e in OUTPOST_REST if (t := run.joined(e, found - 1)) is not None and t <= found + 10]
    return len(joined) == len(OUTPOST_REST), f"{len(joined)} of {len(OUTPOST_REST)} entered combat within 10 s"


def nobody_knows(run):
    """Nobody comes west of the house, where the player is: they have no way to know."""
    who = [e for e in run.enemies if any(x < 9 * M for _, x, _, _ in run.rows[e])]
    return not who, f"{len(who)} came to the player's side"


def soon_calm(run):
    """After a noise alone, everyone is out of combat again within 30 s."""
    noise = run.step("noise")
    last = max((run.last_combat(e) for e in run.enemies), default=0) - noise
    return last <= 30, f"the last one gave up {last:.0f} s after the noise" + (", or later: the run ended" if noise + last > run.length - 1 else "")


HEARERS = (1, 2, 3, 4)                                  # the west and middle rooms, 53 m or more from the outpost: no shout reaches them
WITNESSES = (7, 8, 9)                                   # the outpost


def two_groups_apart(run):
    """Whether the scenario worked: the outpost saw the player, the house only heard the shot, and nobody saw them after it."""
    noise = run.step("noise")
    seen = [e for e in run.log if e.kind == "detect"]
    return (any(e.enemy in WITNESSES and e.time < noise for e in seen) and not any(e.enemy in HEARERS or e.time > noise + 0.5 for e in seen)
            and any(run.joined(e, noise) is not None for e in HEARERS))


def hearers_calm(run):
    """Those who only heard the shot are out of combat again within 30 s of it."""
    noise = run.step("noise")
    last = max(run.last_combat(e) for e in HEARERS) - noise
    return last <= 30, f"the last one who only heard it gave up {last:.0f} s after the noise"


def witnesses_search(run):
    """Somebody of the group that saw the player is still in combat 75 s after they were gone."""
    left = [e for e in WITNESSES if run.in_combat_at(e, run.step("noise") + 75)]
    return bool(left), f"{len(left)} of the outpost still searching after 75 s"


# Goals: what good enemies would do, agreed on as six plays in the killhouse. Not what they do today.
def react_one_by_one(run):
    """The first and the last to join after a shout are 0.5 to 2.5 s apart."""
    shouts = run.events("shout", SPOTTER)
    if not shouts:
        return False, "the spotter never shouted"
    joined = [t for e in run.house if e != SPOTTER and (t := run.joined(e, shouts[0].time)) is not None and t <= shouts[0].time + 10]
    if len(joined) < 2:
        return False, f"{len(joined)} joined"
    gap = max(joined) - min(joined)
    return 0.5 <= gap <= 2.5, f"{len(joined)} joined within {gap:.1f} s of each other"


def came_in(run):
    """Every entry into the control room: (time, doorway, enemy)."""
    return sorted((t, name, e) for name, (y, inward) in DOORWAYS.items() for e in run.enemies
                  for t, way in run.passes(e, (1, y, 3, y)) if way == inward)


def in_together(run):
    """The first to come in through each doorway do so no more than 2 s apart. Later pairs can be chance."""
    entries = came_in(run)
    first = {name: next(((t, e) for t, n, e in entries if n == name), None) for name in DOORWAYS}
    seen = "entries: " + ", ".join(f"{sum(n == name for _, n, _ in entries)} {name}" for name in DOORWAYS)
    if not all(first.values()):
        return False, seen
    (t0, e0), (t1, e1) = first.values()
    return e0 != e1 and abs(t0 - t1) <= 2, f"{seen}; the first of each {abs(t0 - t1):.1f} s apart"


def wait_then_push(run):
    """From the moment somebody stands outside each doorway, 8 to 20 s until the first comes in."""
    near = {"south": (0, 1, 8, 7), "north": (0, 13, 8, 19)}
    times = {}
    for name, (x0, y0, x1, y1) in near.items():
        times[name] = {round(t, 1) for e in run.enemies for t, x, y, f in run.rows[e] if "D" not in f and x0 * M < x < x1 * M and y0 * M < y < y1 * M}
    both = min(times["south"] & times["north"], default=None)
    first = min((t for t, _, _ in came_in(run)), default=None)
    if first is None:
        return False, "nobody came in" + ("" if both is None else f", though both doorways were covered from {both:.0f} s on")
    if both is None or first < both:
        return False, f"the first came in at {first:.0f} s, before both doorways were covered"
    return 8 <= first - both <= 20, f"the first came in {first - both:.1f} s after both doorways were covered"


def pin_and_flank(run):
    """After the player slips away two leave the house by another way than the front, while somebody else fires. The hiding
    place is on their way, so the first may run into the player: the other has 10 s from then on."""
    hidden = max(t for t, text in run.steps if text.startswith("noise")) + 5      # half a second, then the way around the corner
    found = min((e.time for e in run.log if e.kind == "detect" and e.time > hidden), default=None)
    until = min(hidden + 30, found + 10 if found else run.length)
    ways = {}
    for name, door in HOUSE_EXITS.items():
        out = 1 if name in ("north", "back") else -1
        ways[name] = {e for e in run.house if any(way == out and t <= until for t, way in run.passes(e, door, hidden - 5))}
    around = set().union(*(who for name, who in ways.items() if name != "front"))
    pinning = set(run.shots(hidden, min(hidden + 15, until))) - around
    left = ", ".join(f"{len(who)} {name}" for name, who in ways.items() if who) or "nobody"
    seen = "never found again" if found is None else f"found again after {found - hidden:.0f} s"
    return len(around) >= 2 and bool(pinning), f"{seen}; {len(pinning)} others fired, out of the house: {left}"


# Its doors, and which way is in.
BACK_ROOM = {"west": (15, 4, 15, 6, 1), "north": (19, 9, 21, 9, -1), "north-east": (27, 9, 29, 9, -1), "south": (27, 3, 29, 3, 1)}


def both_sides(run):
    """The room the player left by is entered through two of its doors, by two enemies, within 30 s. Someone who comes in
    twice, by one door and then the other, doesn't hide the others who used them."""
    gone = left_at(run)
    hits = {name: sorted((t, e) for e in run.house for t, way in run.passes(e, door, gone) if way == inward and t <= gone + 30)
            for name, (*door, inward) in BACK_ROOM.items()}
    text = ", ".join(f"{name} " + (f"after {found[0][0] - gone:.0f} s" if found else "never") for name, found in hits.items())
    pairs = ((e, other) for name, found in hits.items() for _, e in found for door, more in hits.items() if door != name for _, other in more)
    return any(e != other for e, other in pairs), text


KILLED = 1                                              # who dies in the quiet kill: the one in the south-west room
OPENINGS = [(x0 if x0 == x1 else start + 1, y0 if y0 == y1 else start + 1)              # their middles
            for x0, y0, x1, y1, gaps in WALLS if 10 <= x0 and x1 <= 30 for _, start in gaps]


HEARS_BODY = 11                                         # meters: how far the fall carries, on purpose about as far as a suppressed shot


def nearest_friend(run):
    """How far from the body the next one alive is when the others can hear it fall, in meters. The plugin makes that noise
    2 to 3 s after the death, and by then they have moved. It logs none if somebody is in a fight already."""
    time = min((e.time for e in run.log if e.kind == "fell"), default=run.died(KILLED) + 3)
    at = {e: min(run.rows[e], key=lambda r: abs(r[0] - time)) for e in run.house}
    return min(math.dist(at[e][1:3], at[KILLED][1:3]) for e in run.house if e != KILLED and "D" not in at[e][3]) / METER


def body_calls(run):
    """The body is found, and at least three others are in combat within 10 s of that. Without anyone in earshot of the
    fall, a run says nothing about this."""
    if (near := nearest_friend(run)) > HEARS_BODY:
        return None, f"nobody in earshot, the nearest was {near:.1f} m away"
    found = body_found(run)
    if found is None:
        return False, "nobody noticed the body"
    joined = [e for e in run.house if e != KILLED and run.in_combat_at(e, found + 10)]
    return len(joined) >= 4, f"noticed after {found - run.died(KILLED):.0f} s, {len(joined)} in combat 10 s later"


def doors_held(run):
    """Ten seconds after the body is noticed, somebody stands within 3 m of at least four different openings of the house.
    Counts the same runs as the alarm."""
    if (near := nearest_friend(run)) > HEARS_BODY:
        return None, f"nobody in earshot, the nearest was {near:.1f} m away"
    found = body_found(run)
    if found is None:
        return False, "nobody noticed the body"
    at = [min(run.rows[e], key=lambda r: abs(r[0] - found - 10)) for e in run.house if e != KILLED]
    held = set()
    for _, x, y, f in at:
        door = min(OPENINGS, key=lambda o: math.dist((x, y), (o[0] * M, o[1] * M)))
        if "D" not in f and math.dist((x, y), (door[0] * M, door[1] * M)) <= 3 * METER:
            held.add(door)
    return len(held) >= 4, f"{len(held)} held"


def nobody_cheats(run):
    """Nobody comes within 5 m of the player before anyone has seen or heard them there."""
    shot = run.step("noise")
    until = min((e.time for e in run.log if e.kind == "detect" and e.time > shot + 2), default=run.length)
    where = {round(t, 1): (x, y) for t, x, y in run.player}
    near = [t for e in run.enemies for t, x, y, f in run.rows[e] if shot + 2 < t < until and "D" not in f
            and (at := where.get(round(t, 1))) and math.dist((x, y), at) < 5 * METER]
    return not near, "nobody came close" if not near else f"somebody came close after {min(near) - shot:.0f} s"


LAST_TWO = (5, 6)                                       # north-east room and the corridor's east end


def two_left(run):
    return max(t for t, text in run.steps if text.endswith(".kill"))


def home_at(run, enemy):
    """When the enemy is past the screen for good."""
    away = [t for t, x, _, _ in run.rows[enemy] if x < SCREEN * M]
    return max(away, default=0) if run.rows[enemy][-1][1] > SCREEN * M else None


def last_two_leave(run):
    """Both are at the outpost within 45 s and still there at the end."""
    since = two_left(run)
    times = [home_at(run, e) for e in LAST_TWO]
    text = ", ".join("not there" if t is None else f"there after {t - since:.0f} s" for t in times)
    return all(t is not None and t - since <= 45 for t in times), text


def cover_each_other(run):
    """While one of them runs and the other sees the player, the other fires at least once within a second, at least 40% of
    the time. In 11,000 recorded seconds of other fights, enemies who stand and see the player do so 56% of the time: the
    rest is aiming and reloading. Without the player in sight both run. Less than 3 s say nothing."""
    since, share = two_left(run), []

    def sees(enemy, time):
        return max((e for e in run.log if e.enemy == enemy and e.kind in ("detect", "lose") and e.time <= time),
                   key=lambda e: e.time, default=None)
    for one, other in (LAST_TWO, LAST_TWO[::-1]):
        shots = [t for t, _, _, f in run.rows[other] if "F" in f]
        rows = [r for r in run.rows[one] if r[0] >= since]
        for a, b in zip(rows[::10], rows[10::10]):      # a second apart
            last = sees(other, a[0])
            if math.dist(a[1:3], b[1:3]) > 1.5 * METER and a[1] < SCREEN * M and last and last.kind == "detect":
                share.append(any(abs(t - a[0]) <= 1 for t in shots))
    text = f"{sum(share)} of {len(share)} seconds with one running and the player in the other's sight"
    return (None if len(share) < 3 else sum(share) / len(share) >= 0.4), text


def outpost_holds(run):
    """Nobody from the outpost comes through the screen."""
    who = [e for e in run.outpost if any(x < SCREEN * M for _, x, _, _ in run.rows[e])]
    return not who, f"{len(who)} left it"


RUSHED = 3                                              # who stands in the north-west room
RUSH_END = (12, 12.6)                                   # where the player stops


def rushed_at(run):
    """When the player gets to their place in the north-west room. The trace has no line for a move or a wait."""
    return next(t for t, x, y in run.player if math.dist((x, y), (RUSH_END[0] * M, RUSH_END[1] * M)) < 0.5 * METER)


def gives_ground(run):
    """The one in the room leaves it within 8 s of the player coming in, by the other door."""
    came = rushed_at(run)
    left = next((t - came for t, way in run.passes(RUSHED, (16, 14, 16, 16), came - 3) if way == 1), None)
    return left is not None and left <= 8, "stayed" if left is None else f"left by the other door after {left:.0f} s"


def shut_behind(run):
    """Somebody stands in the corridor within 6 m of the door the player used, at the latest 8 s after they came in."""
    came = rushed_at(run)
    times = [t - came for e in run.enemies for t, x, y, _ in run.rows[e]
             if t >= came and 9 * M < y < 11 * M and math.dist((x, y), (12 * M, 11 * M)) < 6 * METER]
    return bool(times) and min(times) <= 8, f"after {min(times):.0f} s" if times else "never"


def few_follow(run):
    """At most one comes in after the player through the same door in the first 10 s."""
    came = rushed_at(run)
    who = {e for e in run.enemies for t, way in run.passes(e, (11, 11, 13, 11), came - 1) if way == 1 and t <= came + 10}
    return len(who) <= 1, f"{len(who)} followed"


def follow_to_outpost(run):
    """Whether anyone goes as far as the outpost. Otherwise something may hold them back."""
    who = [e for e in run.house if any(x > SCREEN * M for _, x, _, _ in run.rows[e])]
    far = max(run.house, key=run.farthest)
    return bool(who), f"{len(who)} went past the screen; the farthest got {run.farthest(far) / METER:.0f} m from its place"


# ---------------------------------------------------------------- scenarios
@dataclass
class Check:
    text: str
    judge: Callable
    share: float = 1.0          # of the runs that must pass
    goal: bool = False          # what the AI should do one day; not reaching it is no failure


@dataclass
class Scenario:
    about: str
    steps: list
    checks: list
    repeat: int
    worked: Callable = lambda run: True     # False: the run says nothing about the behavior
    usual: bool = True                      # part of a session that doesn't name its scenarios


SPOTTED = [disarm(SPOTTER), "wait 1", place(24, 5.8, 0), f"until {SPOTTER} 10"]     # in the spotter's closed room

# Behind the screen at the far east end, on the ground: 57 m up in the air, enemies in the house stopped moving. The
# outpost would see the player there, so it leaves for this scenario.
HIDE = ["vanish", place(51, 10, 270)]
NO_OUTPOST = ["console {%d}.disable" % i for i in range(IN_HOUSE, len(SPOTS))]

SCENARIOS = {
    "quiet": Scenario("The player stands still in the control room, out of everyone's sight.",
                      ["wait 20"], [Check("Nobody notices a hidden player", nobody_reacts)], 2),
    "gunshot": Scenario("A gunshot in the front yard. The base game handles this, so if it fails, distrust the rest.",
                        [place(7, 10.6, 90), "noise 100", "wait 20"], [Check("A gunshot draws enemies", gunshot_draws)], 2),
    "shout": Scenario("The spotter, without weapons, finds the player in its closed room. Nobody else can see either of them.",
                      [*SPOTTED, "wait 15"],
                      [Check("Others in the house join after the shout, before anyone fires", shout_draws, 0.8),
                       Check("The outpost, over 40 m away, doesn't join", outpost_stays_out, 0.8),
                       Check("They react one after another, over 0.5 to 2.5 s", react_one_by_one, 0.7, goal=True)], 5),
    "silenced": Scenario("The spotter is killed as soon as it notices the player, before it can shout.",
                         [*SPOTTED, "console {%d}.kill" % SPOTTER, "wait 15"],
                         [Check("A spotter killed before it shouts tells nobody, until they hear the fall or find the body", nobody_learns)], 3, spotter_dies_silent),
    "search": Scenario("Seen in the corridor, the player runs to the control room and is gone.",
                       [*NO_OUTPOST, place(18, 10.3, 90), "wait 4", *move((5, 10.3), (5, 14.2), (2, 14.2), (2, 10.5)), *HIDE, "wait 100"],
                       [Check("Enemies come into the control room", enter_control_room, 0.8),
                        Check("They come in through both doorways", use_both_doorways, 0.6),
                        Check("They search for at least 75 seconds", keep_searching, 0.8),
                        Check("They check at least 6 of the 8 small rooms within 90 s", check_rooms, 0.7, goal=True)], 3),
    "glimpse": Scenario("Seen for a moment in the corridor, the player is gone.",
                        [*NO_OUTPOST, place(14, 10, 90), f"until {CORRIDOR} 12", *HIDE, "wait 110"],
                        [Check("They search for at least 75 seconds", keep_searching, 0.8),
                        Check("They check at least 6 of the 8 small rooms within 90 s", check_rooms, 0.7, goal=True)], 4, somebody_fights, usual=False),
    "noise": Scenario("A gunshot in the front yard, and the player is gone before anyone looks.",
                      [*NO_OUTPOST, place(7, 10.6, 90), "noise 100", "wait 0.5", *HIDE, "wait 50"],
                      [Check("Everyone gives up within 30 seconds", soon_calm, 0.8)], 4, somebody_fights, usual=False),
    "two-groups": Scenario("The outpost sees the player, who is then gone. A shot far away is all the house hears.",
                           [*["console {%d}.disable" % i for i in (0, 5, 6)], "wait 1", place(46.5, 7.5, 90), "until 7 12", "wait 0.6",
                            place(7, 10.6, 90), "noise 100", "wait 0.5", "vanish", place(27, 0.6, 270), "wait 80"],
                           [Check("Those who only heard the shot give up within 30 s", hearers_calm, 0.8),
                            Check("Those who saw the player search for at least 75 s", witnesses_search, 0.8)], 6, two_groups_apart, usual=False),
    "body": Scenario("One of the outpost drops dead in view of another, while the player is hidden in the control room.",
                     ["wait 3", "console {%d}.kill" % SENTRY, "wait 90"],
                     [Check("Somebody notices the body within 30 s", body_noticed, 0.7, goal=True),
                      Check("Everybody left at the outpost is alarmed within 10 s of that", body_alarms, 0.7, goal=True),
                      Check("Nobody knows where the player is", nobody_knows, 0.8, goal=True)], 4, lambda run: run.died(SENTRY) is not None, usual=False),
    "hole-up": Scenario("Seen in the corridor, the player runs to the control room and stays there, in view of both doorways.",
                        [place(18, 10.3, 90), "wait 4", *move((5, 10.3), (5, 14.2), (2, 14.2), (2, 11.8), (3.1, 10)), "wait 75"],
                        [Check("They come in through both doorways, no more than 2 s apart", in_together, 0.7, goal=True),
                         Check("They cover both doorways first, then push after 8 to 20 s", wait_then_push, 0.7, goal=True)],
                        5, somebody_fights, usual=False),
    "shoot-and-hide": Scenario("Seen in the corridor, the player backs out, fires three times from the front yard and hides around the corner, close to the south wall.",
                               [place(14, 10, 90), f"until {CORRIDOR} 12", *move((7.8, 10)), "noise 100", "wait 0.5", "noise 100", "wait 0.5", "noise 100", "wait 0.5",
                                *move((7.7, 8), (8.4, 3), (9.6, 2.6), (10.4, 2.7)), "wait 100"],
                               [Check("One keeps firing while two others leave the house another way", pin_and_flank, 0.7, goal=True)],
                               5, somebody_fights, usual=False),
    "rush": Scenario("The player storms through the front door into the north-west room, where one enemy stands, and stays there.",
                     [place(7.6, 10, 90), "wait 2", *move((10.6, 10), (12, 10.3), RUSH_END), "wait 40"],
                     [Check("The one in the room gives it up and leaves by the other door", gives_ground, 0.6, goal=True),
                      Check("The door the player used is covered within 8 s", shut_behind, 0.7, goal=True),
                      Check("At most one follows through that door", few_follow, 0.7, goal=True)], 5, somebody_fights, usual=False),
    "last-two": Scenario("Seen from the corridor, the player fights the house until only two are left, and stays where they are.",
                         [place(21.2, 10.4, 90), "until %d 12" % LAST_TWO[1], "wait 5", *["console {%d}.kill" % e for e in range(5)], "wait 70"],
                         [Check("The last two go back to the outpost and stay there", last_two_leave, 0.7, goal=True),
                          Check("One shoots while the other runs", cover_each_other, 0.7, goal=True),
                          Check("The outpost stays where it is", outpost_holds, 0.9, goal=True)], 5, somebody_fights, usual=False),
    "vanish": Scenario("Seen in the back room, the player runs to its south door and is gone there.",
                       [*NO_OUTPOST, place(17.3, 4.3, 0), "until 2 12", "wait 0.6",
                        *move((19, 4.2), (25.8, 4), (28, 4)), *HIDE, "wait 95"],
                       [Check("The room the player left is entered through two doors within 30 s", both_sides, 0.7, goal=True),
                        Check("They check at least 6 of the 8 small rooms within 90 s", check_rooms, 0.7, goal=True)], 5, somebody_fights, usual=False),
    "quiet-kill": Scenario("From the south door the player kills the one in the south-west room with a suppressed gun, and moves east along the wall.",
                           [*NO_OUTPOST, "wait 3", place(12, 2.4, 0), "console {%d}.kill" % KILLED, "noise 75",
                            *move((13.8, 2.3), (15.4, 1.6), (20, 1.5), (22.4, 1.9), (25.4, 1.8)), "wait 100"],
                           [Check("The body raises the alarm", body_calls, 0.7, goal=True),
                            Check("Four doors are held 10 s after that", doors_held, 0.7, goal=True),
                            Check("Nobody heads for the player before anyone sees or hears them", nobody_cheats, 0.9, goal=True)],
                           5, lambda run: run.died(KILLED) is not None, usual=False),
    "chase": Scenario("The player is seen in the corridor and runs out the back, past the screen to the empty outpost.",
                      [*NO_OUTPOST, place(18, 10.3, 90), "wait 4",
                       *move((20, 10), (22, 9.6), (23.6, 10), (25.2, 10.5), (34.5, 10.4), (39, 10.4), (42.5, 14)), "wait 8",
                       *move((42.5, 17), (45, 17), (45, 14.2), (48, 14.2)), "wait 60"],
                      [Check("Somebody follows as far as the outpost", follow_to_outpost, 0.6, goal=True)], 3, somebody_fights, usual=False),
}


USUAL = [name for name, s in SCENARIOS.items() if s.usual]


def seconds(name):
    """About how long a run takes, with clearing and filling the killhouse."""
    total, at = 20.0, None
    for step in SCENARIOS[name].steps:
        word, *rest = step.split(" ")
        if word == "wait":
            total += float(rest[0])
        elif word in ("place", "move"):
            to = float(rest[0]), float(rest[1])
            total += math.dist(at, to) / RUN_SPEED if word == "move" else 0
            at = to
    return total


def share_out(copies, names=None, repeat=None):
    """The runs for each copy of the game, so that all finish at about the same time. Every scenario is spread over as
    many copies as it can be, so that a slow copy doesn't look like a change in one behavior."""
    order = list(names or USUAL)
    runs = [name for name in order for _ in range(repeat or SCENARIOS[name].repeat)]
    shares = [[] for _ in range(copies)]
    for name in sorted(runs, key=seconds, reverse=True):
        min(shares, key=lambda s: (sum(map(seconds, s)), s.count(name))).append(name)
    return [sorted(s, key=order.index) for s in shares if s]


def plan(names=None, repeat=None, group="raiders"):
    """The text of a plan. A name can come more than once."""
    button, first = GROUPS[group]
    lines = [f"course IronManKillhouse.esp 800 {ARRIVAL[0] * M:.0f} {ARRIVAL[1] * M:.0f} 0 coc IronManKillhouse"]
    lines += [f"quiet {plugin} {quest:X}" for plugin, quest in STARTERS]
    for name in names or USUAL:
        for _ in range(repeat or SCENARIOS[name].repeat):
            lines.append(f"run {name} {button:X} {first:X} {first + len(SPOTS) - 1:X}")
            for step in SCENARIOS[name].steps:
                word, *rest = step.split(" ")
                if word == "until":
                    rest[0] = f"{first + int(rest[0]):X}"
                step = " ".join([word, *rest])
                for i in range(len(SPOTS)):
                    step = step.replace("{%d}" % i, "{%X}" % (first + i))
                lines.append("  " + step)
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", help="scenarios, separated by commas")
    ap.add_argument("--repeat", type=int)
    ap.add_argument("--group", choices=GROUPS, default="raiders")
    ap.add_argument("--copies", type=int, default=1, help="share the runs out over so many plans: plan-1.txt, plan-2.txt, ...")
    a = ap.parse_args()
    names = a.only.split(",") if a.only else None
    unknown = set(names or []) - SCENARIOS.keys()
    if unknown:
        sys.exit(f"unknown: {', '.join(sorted(unknown))}; there are {', '.join(SCENARIOS)}")
    if a.copies < 1:
        sys.exit("--copies must be 1 or more")
    plans = {a.out: plan(names, a.repeat, a.group)}
    if a.copies > 1:
        base, ext = os.path.splitext(a.out)
        shares = share_out(a.copies, names, a.repeat)
        plans = {f"{base}-{i}{ext}": plan(share, 1, a.group) for i, share in enumerate(shares, 1)}
        for path, share in zip(plans, shares):
            print(f"{path}: {len(share)} runs, about {sum(map(seconds, share)) / 60:.0f} minutes")
    for path, text in plans.items():
        with open(path, "w", newline="\n") as f:
            f.write(text)


if __name__ == "__main__":
    main()
