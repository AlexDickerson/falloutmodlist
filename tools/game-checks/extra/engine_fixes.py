"""What the Engine Fixes plugin took over from small mods. Run it with those mods switched off, or it can't tell who did it.

Not covered, because a console can't see it: the lockpick, the glow at workbenches and in previews, the main menu, the silent
player and greetings. For those the log only says that the game's code was as expected.

python check.py --file extra/engine_fixes.py ..."""
import contextlib
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import Wrong, check, m4     # noqa: E402
from session import HOME, OPEN, CantTell        # noqa: E402

FIXES = 26
asked = {"fixes": FIXES, "reload": True, "teammate": 1, "carried": 432, "forgiven": 4, "on_air": ("RadioDiamondCity", "RadioInstituteQuest")}
moved = set()       # people whom a check has put somewhere else: afterwards their body and their place can be apart


def instead(name, value):
    @contextlib.contextmanager
    def fault(game, kit):
        old, asked[name] = asked[name], value
        try:
            yield
        finally:
            asked[name] = old
    return fault


def at_peace(game):
    people = [a for a in game.actors() if not a["dead"] and not a["combat"]]
    if not people:
        raise CantTell("nobody in the room is alive and at peace")
    return people


def someone(game):
    return at_peace(game)[0]["id"]


@check("fixes-on", fault=instead("fixes", FIXES + 1))
def on(game, kit):
    log = game.log("EngineFixes")
    if log is None:
        raise Wrong("Engine Fixes didn't load.")
    if bad := re.findall(r"not possible: (.*?)\.", log):
        raise Wrong(f"The game's code wasn't as expected for: {', '.join(bad)}.")
    found = len(re.findall(r"\bon: ", log))
    if found != asked["fixes"]:
        raise Wrong(f"{found} fixes are on instead of {asked['fixes']}.")
    fog = re.search(r"no fog in (\d+) interiors and (\d+) lighting", log)
    return f"All {found} parts found their place in the game. The fog is gone from {fog[1]} interiors and {fog[2]} lighting templates."


def stays(game):
    return len(re.findall("the view stays", game.log("EngineFixes") or ""))


def press_in_reload(game, person):
    """Presses the key for the view in the middle of a reload, and says who kept the view as it was."""
    m4(game)
    game.settle()
    game.run("!press PrimaryAttack 0.5", "!wait 1")
    game.view(person)
    first = person == "First"
    if (game.number("player.ispc1stperson") == 1) != first:
        raise CantTell(f"the player wasn't in {person.lower()} person before the key was pressed")
    before = stays(game)
    reload = ("!press ReadyWeapon 0.1", "!wait 0.8") if asked["reload"] else ()
    states = game.watch(6, every=0.2, first=(*reload, "!press TogglePOV 0.1"))
    if reload and not any(s["gun_state"] == 4 for s in states[:3]):
        raise CantTell("the gun wasn't being reloaded when the key was pressed")
    if (game.number("player.ispc1stperson") == 1) != first:
        raise Wrong(f"The key for the view still changes it, from {person.lower()} person.")
    starts = sum(b["gun_state"] == 4 and a["gun_state"] != 4 for a, b in zip(states, states[1:]))
    if starts or states[-1]["gun"]["loaded"] < states[-1]["gun"]["capacity"]:
        raise Wrong(f"After the key, the reload started {starts} more times and ended with {states[-1]['gun']['loaded']} rounds.")
    return "our plugin" if stays(game) > before else "the game itself"


@check("view-in-reload", fault=instead("reload", False), left="Whether the hands look right after a reload in third person.")
def view(game, kit):
    """The fault presses the key without a reload, where the view has to change."""
    try:
        who = {person: press_in_reload(game, person) for person in ("First", "Third")}
    finally:
        game.view("First")
    return f"The key for the view does nothing during a reload, and the reload ends once. Stopped by {who['First']} in first person and by {who['Third']} in third."


@check("walk-through-companion", fault=instead("teammate", 0))
def walk(game, kit):
    """Somebody stands in the way as a companion, and the player walks two seconds straight ahead."""
    who = someone(game)
    moved.add(who)
    home = [game.number(f"{who}.getpos {axis}") for axis in "xyz"]
    game.ready(OPEN)
    game.run(f'{who}.cf "Actor.SetPlayerTeammate" {asked["teammate"]} 0 0', f'{who}.cf "Actor.SetRestrained" 1',
             f"{who}.moveto player", f"{who}.setpos x {HOME[0] + 150}", f"{who}.setpos y {HOME[1]}", "!wait 1.5")
    start = game.number(f"{who}.getpos x")
    game.ready(OPEN)
    game.run("!press Forward 2", "!wait 2.5")
    place, end = game.state()["place"], game.number(f"{who}.getpos x")
    game.run(f'{who}.cf "Actor.SetRestrained" 0', f'{who}.cf "Actor.SetPlayerTeammate" 0 0 0',
             *(f"{who}.setpos {axis} {value}" for axis, value in zip("xyz", home)))
    if place[0] < HOME[0] + 220 or abs(place[1] - HOME[1]) > 15 or abs(end - start) > 15:
        raise Wrong(f"The player went {place[0] - HOME[0]:.0f} ahead and {place[1] - HOME[1]:.0f} aside, and the companion 150 ahead moved by {end - start:.0f}.")
    return f"The player walks straight through a companion, {place[0] - HOME[0]:.0f} units in two seconds."


@check("companion-carry-weight", fault=instead("carried", 433), left="Whether the number looks right in the trade menu.")
def carry(game, kit):
    who = someone(game)
    game.run(f'{who}.cf "Actor.SetPlayerTeammate" 1 0 0', f"{who}.setav carryweight 432", f"{who}.openactorcontainer 1", "!wait 2")
    menus = game.state()["menus"]
    game.run('cgf "UI.CloseMenu" "ContainerMenu"', "!wait 1", f'{who}.cf "Actor.SetPlayerTeammate" 0 0 0')
    if "ContainerMenu" not in menus:
        raise CantTell("the trade menu didn't open")
    said = re.findall(r"the most a companion can carry is (\d+) here, not (\S+)", game.log("EngineFixes") or "")
    if not said:
        raise Wrong("The trade menu still shows FallUI's fixed number.")
    if int(said[-1][0]) != asked["carried"]:
        raise Wrong(f"The trade menu shows {said[-1][0]} instead of {asked['carried']}.")
    return f"The trade menu shows {said[-1][0]} instead of FallUI's {said[-1][1]}."


@check("stations-on-air", fault=instead("on_air", ("DLC04RadioQuest",)))
def stations(game, kit):
    """Nothing else starts these quests in the test room. The fault asks for Nuka-World's, which only runs once it's found."""
    if silent := [quest for quest in asked["on_air"] if game.number(f"getqr {quest}") != 1]:
        raise Wrong(f"These radio stations don't broadcast: {', '.join(silent)}.")
    started = re.findall(r"starting (\w+), which has never run", game.log("EngineFixes") or "")
    return f"Diamond City Radio and Classical Radio are on the air. Started by our plugin in this log: {', '.join(started) or 'none'}."


@check("stray-hit", fault=instead("forgiven", 0))
def stray(game, kit):
    """One shot at somebody neutral. Friends forgive hits only in a fight, so this allows them in peace too. Something can
    stand in the way, so it tries the three nearest people, apart from those whom an earlier check has moved."""
    m4(game)
    near = sorted((a for a in at_peace(game) if a["id"] not in moved), key=lambda a: a["distance"])[:3]
    missed = []
    try:
        game.run(f"setgs iFriendHitNonCombatAllowed {asked['forgiven']}")
        for a in near:
            who, away = a["id"], round(a["distance"])
            game.run(f"{who}.setav health 1000", "!wait 0.5")
            try:
                hits, _ = game.shoot(who, 1)
            except CantTell as why:
                missed.append(str(why))
                continue
            if not hits:
                missed.append(f"{who}, {away} away, wasn't hit")
                continue
            game.run("!wait 2")
            angry = next((b["combat"] for b in game.actors() if b["id"] == who), None)
            if angry is None:
                raise CantTell(f"{who} was gone after the hit")
            if angry:
                raise Wrong(f"Somebody neutral, {away} away, fights the player after a single hit.")
            return f"Somebody neutral, {away} away, forgives a hit as a friend would."
    finally:
        game.run("setgs iFriendHitNonCombatAllowed 0")
    raise CantTell(f"no shot hit: {'; '.join(missed) or 'nobody was left to aim at'}")
