"""The areas prototype (plugins/areas): the view out of Sanctuary, and walking out of it onto the travel map.

python check.py --file extra/areas.py ...   (needs PrismaUI, so without --no-ui)

Set AREAS_PICTURES to a folder to keep pictures."""
import contextlib
import ctypes
import json
import os
import re
import time
from pathlib import Path

from checks import Wrong, check
from session import CantTell

ENTER, ESCAPE, DOWN = 13, 27, 40
CLEAR = "Fallout4.esm", "02B52A"
# x, y, height, heading and whether the player floats there, above the trees. They look toward Corvega and downtown, from where the
# land hides them least. The same places as tools/areas/before.json, which shows them without the plugin.
VIEWS = {"road": (-72474, 84489, 7530, 144, False), "hill": (-90612, 89716, 9110, 140, False),
         "above-street": (-80768, 88175, 9150, 143, True), "above-hill": (-90612, 89716, 10500, 140, True)}
LEXINGTON = {"lexington-north": (-36190, 46500, 3214, 345, False),
             "lexington-east": (-24200, 41000, 2838, 90, False),
             "lexington-west": (-42600, 40000, 3919, 280, False),
             "lexington-above": (-33000, 40500, 4626, 20, True),
             "lexington-above-south": (-33000, 40500, 4626, 140, True),
             "lexington-north-west": (-41000, 45900, 3421, 350, False),
             "lexington-north-middle": (-32500, 47400, 3074, 0, False),
             "lexington-north-east": (-26500, 44800, 3031, 30, False),
             "lexington-wrecks-coupe": (-40134, 46305, 3349, 310, False),
             "lexington-wrecks-trailer": (-35524, 47225, 3233, 310, False),
             "lexington-wrecks-bus": (-30300, 47300, 3350, 327, False),
             "lexington-wrecks-van": (-28298, 46019, 3001, 80, False),
             "lexington-wrecks-flatbed": (-26805, 45073, 3013, 80, False),
             "lexington-center": (-33000, 42500, 3155, 355, False)}
# Close to the edge and facing out, on open streets from where the buildings hide least.
CAMBRIDGE = {"cambridge-north-west": (-24180, 17080, 2068, 46, False),
             "cambridge-north": (-18612, 17080, 1927, 46, False),
             "cambridge-north-east": (-13812, 17464, 1397, 6, False),
             "cambridge-church": (-7284, 17656, 956, 37, False),
             "cambridge-east": (6924, 12856, 758, 67, False),
             "cambridge-river-east": (5580, 2104, 595, 138, False),
             "cambridge-river-middle": (-13044, -4616, 881, 120, False),
             "cambridge-river-south": (-13044, -4616, 881, 180, False),
             "cambridge-river-west": (-30324, -3464, 951, 130, False),
             "cambridge-west": (-29748, -4232, 959, 260, False),
             "cambridge-west-north": (-30708, 7672, 1319, 310, False),
             "cambridge-above-river": (-13044, -4616, 2300, 150, True),
             "cambridge-above-north": (-13812, 17464, 2800, 6, True)}
# One street spot for each side, from where the buildings and trees hide least.
CONCORD = {"concord-north-west": (-61240, 78784, 6307, 297, False),
           "concord-north": (-54712, 78016, 6400, 336, False),
           "concord-east": (-51832, 73408, 5727, 97, False),
           "concord-south-east": (-54328, 64960, 5782, 149, False),
           "concord-south": (-65656, 66112, 6267, 149, False),
           "concord-west": (-66424, 67648, 6539, 310, False)}
SALEM = {"salem-north-west": (80884, 84740, 1247, 339, False),
         "salem-north-east": (96436, 88388, 495, 44, False),
         "salem-east": (100852, 85508, 553, 126, False),
         "salem-south-east": (95092, 73604, 451, 142, False),
         "salem-south": (91636, 68228, 381, 161, False),
         "salem-west": (80884, 84356, 1237, 304, False)}
AIRPORT = {"airport-north": (56776, 12644, 865, 32, False),
           "airport-north-east": (57928, 6884, 712, 123, False),
           "airport-east": (63304, -5596, 512, 94, False),
           "airport-south-east": (61192, -14428, 464, 196, False),
           "airport-south-west": (47944, -9436, 377, 212, False),
           "airport-west": (41032, 1316, 393, 283, False),
           "airport-north-west": (41224, 5348, 656, 324, False)}
QUINCY = {"quincy-north": (28404, -75620, 551, 24, False),
          "quincy-north-east": (37044, -78692, 409, 63, False),
          "quincy-east": (45492, -89636, 565, 116, False),
          "quincy-south-east": (42036, -92516, 598, 112, False),
          "quincy-south": (28596, -95204, 972, 229, False),
          "quincy-west": (19188, -83108, 943, 297, False)}
# Open ground 300 units inside the edge, facing out. A bush or a rock can still be in the way, so there are three.
WAYS_OUT = (-91441, 97205, 7830, 349), (-80457, 81296, 7235, 188), (-96200, 92250, 7850, 270)
# Three ways toward the edge of Sanctuary, each from 23, 11 and 4 meters, and one look along it.
EDGE = {"edge-north-1-far": (-91193, 95929, 8109, 349, False),
        "edge-north-2-nearer": (-91346, 96714, 7869, 349, False),
        "edge-north-3-close": (-91441, 97205, 7829, 349, False),
        "edge-north-4-along": (-91441, 97205, 7829, 60, False),
        "edge-south-1-far": (-80276, 82583, 7299, 188, False),
        "edge-south-2-nearer": (-80387, 81791, 7236, 188, False),
        "edge-south-3-close": (-80457, 81296, 7232, 188, False),
        "edge-south-4-along": (-80457, 81296, 7232, 260, False),
        "edge-west-1-far": (-94900, 92250, 7882, 270, False),
        "edge-west-2-nearer": (-95700, 92250, 7859, 270, False),
        "edge-west-3-close": (-96200, 92250, 7844, 270, False),
        "edge-west-4-along": (-96200, 92250, 7844, 340, False)}
# Beacon Hill. The first group shows the skyline, so it is taken with and without the towers.
TOWERS = {"beacon-bridge-near": (9662, -3051, 605, 284, False),
          "beacon-bridge": (8075, -2901, 606, 284, False),
          "beacon-exit-east": (18475, -469, 864, 90, False),
          "beacon-exit-southwest": (10197, -7877, 714, 230, False),
          "beacon-roof-west": (13157, 293, 1908, 280, False),
          "beacon-roof-north": (13157, 293, 1908, 335, False),
          "beacon-street": (16955, -1250, 823, 268, False),
          "beacon-river-north": (12318, -1480, 572, 2, False),
          "beacon-square-south": (17930, 261, 816, 195, False)}
WALLS = {"beacon-gap-06": (17294, -5108, 659, 131, False),
         "beacon-gap-07": (16463, -5694, 647, 120, False),
         "beacon-gap-08": (15932, -6491, 662, 176, False),
         "beacon-gap-09": (14641, -7246, 655, 150, False),
         "beacon-gap-13": (11029, -5547, 537, 186, False),
         "beacon-climb": (20008, -3735, 1110, 180, False)}
MORE_GAPS = {"01": (18974, 3733, 560, 86), "02": (19239, 3606, 568, 66), "03": (19105, 2695, 735, 136),
             "04": (20580, -2981, 696, 114), "05": (19491, -4861, 552, 195), "10": (13365, -9523, 651, 120),
             "11": (12902, -9829, 686, 176), "12": (11136, -9148, 780, 222)}
EXITS = {"main street": (18950, -470, 880, 90), "bridge to Cambridge": (8075, -2901, 620, 286),
         "river road": (10197, -7877, 730, 218)}
# For each neighborhood of Boston: spots in front of its exits and blocked gaps, facing them, and roofs that people can climb.
SPOTS = json.loads(Path(__file__).with_name("areas_spots.json").read_text(encoding="utf-8"))
# Boston's neighborhoods stand together on the travel map, Diamond City first and the place last.
CITY = ["Diamond City", *SPOTS, "Custom House Tower"]
# The rest of the list.
TOWNS = ["Lexington", "Concord", "Salem", "Quincy", "Malden", "Nahant", "Natick", "Revere", "West Roxbury",
         "Glowing Sea North", "Glowing Sea West", "Glowing Sea East"]
FIGHT_CELL = "USAFSatellite01"        # a small interior with a handful of raiders
PARENT = "AreasCover.esp", "000800"      # the towers hang on it
DOOR = "Fallout4.esm", "0A0EF9"         # the only door out of Custom House Tower
swap = {"steps": 3, "door": True, "god": None}


@contextlib.contextmanager
def no_steps(game, kit):
    swap["steps"] = 0
    try:
        yield
    finally:
        swap["steps"] = 3


@contextlib.contextmanager
def no_door(game, kit):
    swap["door"] = False
    try:
        yield
    finally:
        swap["door"] = True


def pid(game):
    slot = str(game.slots.slot(game.claim, game.copy))
    with game.slots.state() as (state, _):
        return state["games"][slot]["process"][0]


def window():
    import pictures     # late: it brings checks of its own along
    return pictures


def picture(game, name):
    if folder := os.environ.get("AREAS_PICTURES"):
        Path(folder).mkdir(parents=True, exist_ok=True)
        image = window().take(pid(game))
        image.convert("RGB").save(Path(folder) / f"{name}.jpg", quality=88)


def key(game, code):
    """A key for our page. !press doesn't reach PrismaUI."""
    user, handle = ctypes.WinDLL("user32"), window().window_of(pid(game))
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    scan = user.MapVirtualKeyW(code, 0) << 16 | (1 << 24 if code in (37, 38, 39, 40) else 0)
    user.PostMessageW(handle, 0x100, code, 1 | scan)
    time.sleep(0.06)
    user.PostMessageW(handle, 0x101, code, 1 | scan | 0xC0000000)
    time.sleep(0.3)


def said(game, pattern, since=0):
    return re.findall(pattern, (game.log("Areas") or "")[since:])


def length(game):
    return len(game.log("Areas") or "")


def wait_for(game, pattern, since, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if found := said(game, pattern, since):
            return found[-1]
        time.sleep(1)
    return None


def go(game, cell, area="Sanctuary"):
    """Works from anywhere, so these checks don't need the clear spot in the test room."""
    if len(said(game, "travel map opened")) > len(said(game, "travel map closed")):
        key(game, ESCAPE)       # an earlier check stopped halfway
    since = length(game)
    there = (said(game, r"the player is in (.*)") or [""])[-1].strip() == area     # then the plugin has nothing new to say
    if swap["god"] != game.claim:       # it's a switch, so a second time would turn it off again
        swap["god"] = game.claim
        game.run("tgm")
    game.run(f"coc {cell}")
    if there:
        time.sleep(15)
    elif not wait_for(game, f"the player is in {area}", since, 90):
        raise CantTell(f"the player didn't get to {cell}, or the plugin didn't notice")
    game.run("!wait 4", f"fw {game.form(*CLEAR)}", "set gamehour to 12", "!wait 2")


def stand(game, place, floating=False):
    """Someone who floats needs a "tcl" afterwards. Without key presses the game goes over to its idle camera, which looks elsewhere."""
    x, y, z, heading = place
    game.run("tcl", f"player.setpos x {x}", f"player.setpos y {y}", f"player.setpos z {z}", *([] if floating else ["tcl"]), "player.setangle x 0", f"player.setangle z {heading}", "!wait 5", 'cgf "Game.ForceFirstPerson"', "!wait 1")


def walk_out(game):
    """Walks over the edge until the travel map opens. Says where the player got to if it never does, to tell a player who was
    stopped from an edge that the plugin didn't notice."""
    got = []
    for spot in WAYS_OUT:
        stand(game, spot)
        since = length(game)
        if swap["steps"]:
            game.run(f"!press Forward {swap['steps']}")
        if wait_for(game, "travel map opened", since, 8):
            return None
        place = game.state()["place"]
        got.append(f"{spot[0]} {spot[1]} to {place[0]:.0f} {place[1]:.0f}")
    return "the player got from " + ", then from ".join(got)


@check("areas-view", group="areas", controls=False, left="Whether the view out of Sanctuary looks like open country.")
def view(game, kit):
    go(game, "SanctuaryExt")
    return look(game, VIEWS)


@check("areas-lexington", group="areas", controls=False, left="What still shows past the edge of Lexington, where the land hides least.")
def lexington(game, kit):
    go(game, "LexingtonExt", "Lexington")
    return look(game, LEXINGTON)


@check("areas-cambridge", group="areas", controls=False, left="What still shows past the edge of Cambridge, above all across the river.")
def cambridge(game, kit):
    go(game, "CambridgePDExt", "Cambridge")
    return look(game, CAMBRIDGE)


@check("areas-concord", group="areas", controls=False, left="What still shows past the edge of Concord.")
def concord(game, kit):
    go(game, "ConcordExt", "Concord")
    return look(game, CONCORD)


@check("areas-salem", group="areas", controls=False, left="What still shows past the edge of Salem.")
def salem(game, kit):
    go(game, "SalemExt03", "Salem")
    return look(game, SALEM)


@check("areas-airport", group="areas", controls=False, left="What still shows past the edge of Boston Airport.")
def airport(game, kit):
    go(game, "BostonAirportExt04", "Boston Airport")
    return look(game, AIRPORT, hides=False)


@check("areas-quincy", group="areas", controls=False, left="What still shows past the edge of Quincy.")
def quincy(game, kit):
    go(game, "QuincyRuinsExt02", "Quincy")
    return look(game, QUINCY)


def exits(game):
    """Walks through each exit of Beacon Hill and says what went wrong. Whoever is near dies first, so that nothing stops the player on the way."""
    wrong = []
    for name, place in EXITS.items():
        stand(game, place)
        game.run("killall", "!wait 12")
        here = length(game)
        game.run("!press Forward 7")
        if wait_for(game, "travel map opened", here, 12):
            key(game, ESCAPE)
            game.run("!wait 2")
        else:
            wrong.append(f"the {name} doesn't open the travel map, the player is at {game.state()['place'][:2]}")
    return wrong


@check("areas-beacon-exits", group="areas", controls=False)
def beacon_exits(game, kit):
    go(game, "CabotHouseExt", "Beacon Hill")
    if wrong := exits(game):
        raise Wrong("; ".join(wrong) + ".")
    return "All three exits of Beacon Hill open the travel map."


@check("areas-beacon-hill", group="areas", controls=False, left="Whether the walls look like part of the city, and the towers like real ones: stretched windows from the bridge, hanging or cut off at the bottom.")
def beacon_hill(game, kit):
    since = length(game)
    go(game, "CabotHouseExt", "Beacon Hill")
    if not wait_for(game, "scenery of Beacon Hill appears", since, 5):
        raise Wrong("The plugin didn't switch the towers on: " + "; ".join(said(game, r".*(?:scenery|there is no).*", since)))
    wrong = []
    game.run("tm")
    try:
        parent = game.form(*PARENT)
        for name, (*place, _) in {**TOWERS, **WALLS}.items():
            stand(game, place)
            picture(game, name)
        walls = {name: place for name, (*place, _) in WALLS.items()} | {f"beacon-gap-{n}": place for n, place in MORE_GAPS.items()}
        for name, place in walls.items():     # against each wall for a few seconds
            stand(game, place)
            here = length(game)
            game.run("!press Forward 5", "!wait 6")
            picture(game, f"{name}-pushed")
            if said(game, "walked out of Beacon Hill at .*", here):
                wrong.append(f"{name} lets the player through")
        game.run(f"{parent}.disable", "!wait 4")
        for name, (*place, _) in TOWERS.items():
            stand(game, place)
            picture(game, f"{name}-without")
        game.run(f"{parent}.enable")
    finally:
        game.run("tm")
    # Into the river: turned back. Through each exit: the travel map.
    stand(game, (12100, -256, 540, 270))
    here = length(game)
    game.run("player.setpos x 11450", "!wait 2")
    if not wait_for(game, "walked out of Beacon Hill at .* where there is no exit", here, 5):
        wrong.append("the river bank doesn't turn the player back")
    if said(game, "travel map opened", here):
        wrong.append("the river bank opens the travel map")
        key(game, ESCAPE)
    wrong += exits(game)
    if wrong:
        raise Wrong("; ".join(wrong) + ".")
    return "The 13 walls hold, the river turns the player back, all three exits open the travel map."


@check("areas-towers-cost", group="areas", controls=False)
def towers_cost(game, kit):
    """Frame times with and without the towers, from the bridge and the roof. Needs bLogFrames=1, no frame cap and no PrismaUI."""
    since = length(game)
    go(game, "CabotHouseExt", "Beacon Hill")
    if not wait_for(game, "scenery of Beacon Hill appears", since, 5):
        raise CantTell("the plugin didn't switch the towers on")
    parent, lines = game.form(*PARENT), []
    for name in ("beacon-bridge", "beacon-roof-west", "beacon-street"):
        stand(game, TOWERS[name][:4])
        times = {"disable": [], "enable": []}
        for _ in range(3):      # back and forth, so that a drift hits both alike
            for state in times:
                game.run(f"{parent}.{state}", "!wait 6")
                here = length(game)
                game.run("!wait 11")
                times[state] += [float(t) for t in said(game, r"frames: .* mean ([\d.]+) ms", here)[-1:]]
        if min(map(len, times.values())) < 3:
            raise CantTell("the log has no frame times, so bLogFrames is off")
        lines.append(f"{name}: without {', '.join(f'{t:.2f}' for t in times['disable'])} ms, with {', '.join(f'{t:.2f}' for t in times['enable'])} ms")
    return ". ".join(lines) + "."


@check("areas-edge", group="areas", controls=False, left="Whether the haze along the edge of Sanctuary shows where the area ends, by day and at night.")
def edge(game, kit):
    go(game, "SanctuaryExt")
    look(game, EDGE)
    game.run("set gamehour to 23", "!wait 2")
    look(game, {f"{name}-night": place for name, place in EDGE.items() if "nearer" in name})
    game.run("set gamehour to 12")
    return "Pictures taken. Only a look at them tells whether the mist marks the edge."


def look(game, views, hides=True):
    game.run("tm")
    try:
        for name, (*place, floating) in views.items():
            stand(game, place, floating)
            picture(game, name)
            if floating:        # down first, or the fall kills the player
                x, y, z = place[0], place[1], place[2] - 1390
                game.run(f"player.setpos x {x}", f"player.setpos y {y}", f"player.setpos z {z}", "tcl", "!wait 2")
    finally:
        game.run("tm")
    if not hides:
        return "Pictures taken. Nothing is hidden here."
    found = said(game, r"(\d+) of (\d+) distant shapes are hidden")
    if not found or int(found[-1][0]) == 0:
        raise Wrong("Nothing in the distance was hidden.")
    return f"{found[-1][0]} of {found[-1][1]} distant shapes are hidden."


@check("areas-travel", group="areas", controls=False, fault=no_steps, last=True, left="Whether the travel map looks right, and stays in front of the loading screen for the whole journey.")
def travel(game, kit):
    go(game, "SanctuaryExt")
    since = length(game)
    if short := walk_out(game):
        raise Wrong(f"Walking over the edge didn't open the travel map: {short}.")
    time.sleep(2)
    picture(game, "travel-map")
    key(game, ESCAPE)
    if not wait_for(game, "travel map closed", since, 5):
        raise Wrong("Escape didn't close the travel map.")
    back = game.state()["place"]
    since = length(game)
    if short := walk_out(game):
        raise Wrong(f"The travel map opened only once: {short}.")
    time.sleep(2)
    key(game, ENTER)
    start = time.time()
    for n in range(1, 25):      # the whole journey, to see whether the map stays in front of the loading screen
        time.sleep(max(start + n * 0.75 - time.time(), 0))
        picture(game, f"journey-{n:02}-{time.time() - start:04.1f}s")
        if said(game, "travel map gone", since):
            break
    gone = wait_for(game, r"travel map gone: (.*)", since, 60)
    arrived = wait_for(game, r"arrived in Diamond City: (.*)", since, 120)
    if not arrived:
        raise Wrong("The player didn't arrive in the Diamond City area.")
    if not gone or "the mark is there" not in gone:
        raise Wrong(f"The map didn't end the journey by itself: {gone}.")
    game.run("!wait 4")
    hour = game.number("getglobalvalue gamehour")
    spot = game.state()["place"]
    since = length(game)
    game.run("tm", "set gamehour to 12", "!wait 2")
    picture(game, "gate")
    game.run("!press Forward 10", "!wait 10")        # the press doesn't wait for its own end
    end = game.state()["place"]
    picture(game, "gate-closer")
    if not wait_for(game, r"gate 00077A87 opens", since, 3):
        raise Wrong(f"The gate didn't open. The player walked to {end[0]:.0f} {end[1]:.0f}.")
    game.run("!wait 10")
    picture(game, "gate-open")
    for heading in (90, 180, 270):
        game.run("player.setangle x 0", f"player.setangle z {heading}", "!wait 1")
        picture(game, f"gate-closer-{heading:03}")
    game.run("tm")
    if wait_for(game, "travel map opened", since, 1):
        raise Wrong("Walking toward the gate opened the travel map.")
    return f"The edge opens the map and puts the player back at {back[0]:.0f} {back[1]:.0f}. Arrived at {spot[0]:.0f} {spot[1]:.0f}, walked to {end[0]:.0f} {end[1]:.0f} (the gate is at -15160 -30670), {arrived}, it is now {hour:.1f}."


@check("areas-leave-fight", group="areas", controls=False)
def leave_fight(game, kit):
    """Out of Sanctuary with a raider after the player, and on to the next area."""
    go(game, "SanctuaryExt")
    stand(game, WAYS_OUT[0])
    before = [a["id"] for a in game.actors()]
    game.run(f"player.placeatme {game.form('Fallout4.esm', '0758AF')} 1", "!wait 2")
    enemy = next((a["id"] for a in game.actors() if a["id"] not in before), None)
    if not enemy:
        raise CantTell("no raider appeared")
    game.run(f"{enemy}.setav health 5000", f"{enemy}.startcombat player", "!wait 4")
    if not any(a["combat"] for a in game.actors() if a["id"] == enemy):
        raise CantTell("the raider doesn't fight")
    since = length(game)
    if short := walk_out(game):
        raise Wrong(f"Walking over the edge in a fight didn't open the travel map: {short}.")
    time.sleep(2)
    key(game, ENTER)
    arrived = wait_for(game, r"arrived in (.*)", since, 120)
    if not arrived:
        raise Wrong("The player didn't get away from the fight.")
    if not said(game, "the player leaves a fight", since):
        raise CantTell("the plugin saw no fight when the player left")
    if "still in a fight" in arrived:
        raise Wrong(f"The fight goes on after the journey: {arrived}")
    return f"Left a fight and arrived in {arrived}."


@check("areas-retreat", group="areas", controls=False)
def retreat(game, kit):
    """In an interior with enemies: kill two, search one, flee. Both are back, the searched one can't be searched again. Then
    kill them all and flee: nobody is back."""
    def inside():
        game.run(f"coc {FIGHT_CELL}", "!wait 12")
        return {a["id"]: a for a in game.actors() if a["loaded"]}

    def flee():
        since = length(game)
        game.run("coc SanctuaryExt", "!wait 12")
        line = wait_for(game, r"retreat from the interior (.*)", since, 20)
        if not line:
            raise Wrong("The plugin didn't notice that the player left the interior.")
        return line

    go(game, "SanctuaryExt")
    first = inside()
    if len(first) < 3:
        raise CantTell(f"only {len(first)} enemies in {FIGHT_CELL}")
    one, two, *_ = first
    game.run(f"{one}.kill", f"{two}.kill", "!wait 4", f"{one}.removeallitems player", "!wait 2")
    lines = [flee()]
    second = inside()
    if missing := [e for e in (one, two) if e not in second or second[e]["dead"]]:
        raise Wrong(f"{len(missing)} of 2 dead enemies didn't come back: {lines[0]}")
    game.run(*(f"{e}.kill" for e in second), "!wait 5")
    lines.append(flee())
    if alive := [e for e, a in inside().items() if not a["dead"]]:
        raise Wrong(f"{len(alive)} enemies are back in a cleared place: {lines[1]}")
    flee()
    return "First " + lines[0] + ". Cleared: " + lines[1]


@check("areas-place", group="areas", controls=False, fault=no_door, last=True)
def place(game, kit):
    """To the stand-in for a skyscraper scene, and out through its door."""
    go(game, "SanctuaryExt")
    since = length(game)
    if short := walk_out(game):
        raise CantTell(f"Walking over the edge didn't open the travel map: {short}.")
    time.sleep(2)
    for _ in range(len(CITY) - 1):     # from Sanctuary, Boston comes first on the list
        key(game, DOWN)
    key(game, ENTER)
    arrived = wait_for(game, r"arrived in Custom House Tower: (.*)", since, 90)
    if not arrived:
        raise Wrong("The player didn't arrive in Custom House Tower.")
    game.run("!wait 4")
    picture(game, "place")
    since = length(game)
    if swap["door"]:
        game.run(f"{game.form(*DOOR)}.activate player")
    if not wait_for(game, "travel map opened", since, 12):
        raise Wrong("The door out didn't open the travel map.")
    time.sleep(2)
    picture(game, "travel-map-from-place")
    key(game, ENTER)    # Sanctuary comes first
    back = wait_for(game, r"arrived in Sanctuary: (.*)", since, 120)
    if not back:
        raise Wrong("The player didn't get from the place back to Sanctuary.")
    return f"There: {arrived}. Back: {back}."


def by_map(game, area):
    """From Sanctuary over the travel map, as a player gets there."""
    go(game, "SanctuaryExt")
    since = length(game)
    if short := walk_out(game):
        raise CantTell(f"Walking over the edge didn't open the travel map: {short}.")
    time.sleep(1.5)
    for _ in range([*CITY, *TOWNS].index(area)):        # Sanctuary and its vault aren't on the list, the player is there
        key(game, DOWN)
    key(game, ENTER)
    arrived = wait_for(game, r"arrived in (.*)", since, 120)
    if not arrived or not arrived.startswith(area):
        raise CantTell(f"the travel map led to {arrived} instead of {area}")
    game.run("!wait 5", "set gamehour to 12", f"fw {game.form(*CLEAR)}", "!wait 1")


def land(game, place):
    """Puts the player on a spot of the same area. The console moves along one axis after the other, so the player can cross the line on
    the way, and then the travel map opens or the plugin turns them back. From there the second try is short."""
    for _ in range(3):
        since = length(game)
        stand(game, place[:4])
        if said(game, "travel map opened", since):
            key(game, ESCAPE)
            game.run("!wait 2")
            continue
        x, y = game.state()["place"][:2]
        if abs(x - place[0]) + abs(y - place[1]) < 250:
            return
    raise CantTell(f"the player doesn't stay at {place[:2]}")


def neighborhood(area):
    @check(f"areas-{area.lower().replace(' ', '-')}-closed", group="areas-boston", controls=False, left=f"What the edges of {area} look like.")
    def closed(game, kit):
        """Pushes against the blocked gaps and walks through the exits. AREAS_GAPS says how many gaps, the first ones (default 6, 0 is all)."""
        spots, wrong, early = SPOTS[area], [], []
        many = int(os.environ.get("AREAS_GAPS", 6)) or None
        name = area.lower().replace(" ", "-")
        by_map(game, area)
        game.run("tm")
        try:
            for i, place in enumerate(spots["gaps"][:many], 1):
                land(game, place)
                picture(game, f"{name}-gap-{i:02}")
                here = length(game)
                game.run("!press Forward 4", "!wait 5")
                if said(game, f"walked out of {area} at .*", here):
                    early.append(str(i))        # turned back, but before the wall stopped the player
                if said(game, "travel map opened", here):
                    wrong.append(f"gap {i} opens the travel map")
                    key(game, ESCAPE)
                    game.run("!wait 2")
            for i, place in enumerate(spots["exits"], 1):
                for heading in place[3:]:       # through the middle of the gap, or else to the nearest point of the line
                    land(game, [*place[:3], heading])
                    game.run("killall", "!wait 3")
                    picture(game, f"{name}-exit-{i}")
                    here = length(game)
                    game.run("!press Forward 7")
                    if wait_for(game, "travel map opened", here, 12):
                        key(game, ESCAPE)
                        game.run("!wait 2")
                        break
                else:
                    wrong.append(f"exit {i} doesn't open the travel map, the player is at {game.state()['place'][:2]}")
        finally:
            game.run("tm")
        if wrong:
            raise Wrong("; ".join(wrong) + ".")
        return f"{len(spots['gaps'][:many])} of {len(spots['gaps'])} gaps hold, {len(spots['exits'])} exits open the travel map." + (f" Turned back before the wall at {', '.join(early)}." if early else "")


for area in SPOTS:
    neighborhood(area)


@check("areas-journeys", group="areas-boston", controls=False, last=True)
def journeys(game, kit):
    """Around the whole list: from an exit of each neighborhood to the next one. Takes a picture at each arrival."""
    wrong, names = [], [n for n in CITY if n in SPOTS]
    by_map(game, names[0])
    for here, there in zip(names, names[1:] + names[:1]):
        since = length(game)
        for spot in SPOTS[here]["exits"]:
            land(game, spot)
            game.run("killall", "!wait 2", "!press Forward 7")
            if wait_for(game, "travel map opened", since, 12):
                break
        else:
            wrong.append(f"no exit of {here} opened the map")
            by_map(game, there)
            continue
        time.sleep(1.5)
        rows = ["Sanctuary", "Vault 111", *(n for n in CITY if n != here)]
        for _ in range(rows.index(there)):
            key(game, DOWN)
        key(game, ENTER)
        arrived = wait_for(game, r"arrived in (.*)", since, 120)
        if not arrived or not arrived.startswith(there):
            wrong.append(f"from {here} to {there}: {arrived}")
            by_map(game, there)
            continue
        game.run("!wait 5", "set gamehour to 12", "tm", "!wait 1")
        picture(game, f"arrive-{there.lower().replace(' ', '-')}")
        game.run("tm")
    if wrong:
        raise Wrong("; ".join(wrong) + ".")
    return f"{len(names)} journeys between the neighborhoods of Boston."


@check("areas-towns", group="areas-boston", controls=False, left="What the small towns and the Glowing Sea look like, and what shows past their edges.")
def towns(game, kit):
    """By the travel map to each area outside Boston, with a picture in four directions."""
    wrong = []
    for area in TOWNS:
        try:
            by_map(game, area)
        except CantTell as problem:
            wrong.append(str(problem))
            continue
        game.run("tm")
        for heading in (0, 90, 180, 270):
            game.run("player.setangle x 0", f"player.setangle z {heading}", "!wait 1")
            picture(game, f"{area.lower().replace(' ', '-')}-{heading:03}")
        game.run("tm")
    if wrong:
        raise Wrong("; ".join(wrong) + ".")
    return f"Reached {len(TOWNS)} areas."


@check("areas-roofs", group="areas-boston", controls=False, left="What shows from the highest roofs that people can climb in each neighborhood of Boston.")
def roofs(game, kit):
    wrong, count = [], 0
    for area, spots in SPOTS.items():
        if not spots["roofs"]:
            continue
        try:
            by_map(game, area)
            game.run("tm")
            for i, place in enumerate(spots["roofs"], 1):
                land(game, place)
                picture(game, f"{area.lower().replace(' ', '-')}-roof-{i}")
                count += 1
            game.run("tm")
        except CantTell as problem:
            wrong.append(f"{area}: {problem}")
    if wrong:
        raise CantTell("; ".join(wrong))
    return f"{count} pictures."
