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

FIXES = 14
asked = {"fixes": FIXES, "teammate": 1, "forgiven": 4}


def instead(name, value):
    @contextlib.contextmanager
    def fault(game, kit):
        old, asked[name] = asked[name], value
        try:
            yield
        finally:
            asked[name] = old
    return fault


def someone(game):
    people = [a for a in game.actors() if not a["dead"] and not a["combat"]]
    if not people:
        raise CantTell("nobody in the room is alive and at peace")
    return people[0]["id"]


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


@check("view-in-reload", left="Whether the view and the hands look right after a reload in third person.")
def view(game, kit):
    """Presses the key for the view in the middle of a reload."""
    m4(game)
    game.settle()
    game.run("!press PrimaryAttack 0.5", "!wait 1")
    before = len(re.findall("the view stays", game.log("EngineFixes") or ""))
    states = game.watch(6, every=0.2, first=("!press ReadyWeapon 0.1", "!wait 0.8", "!press TogglePOV 0.1"))
    if not any(s["gun_state"] == 4 for s in states[:3]):
        raise CantTell("the gun wasn't being reloaded when the key was pressed")
    if len(re.findall("the view stays", game.log("EngineFixes") or "")) == before:
        raise Wrong("The key for the view wasn't stopped during a reload.")
    starts = sum(b["gun_state"] == 4 and a["gun_state"] != 4 for a, b in zip(states, states[1:]))
    if starts or states[-1]["gun"]["loaded"] < states[-1]["gun"]["capacity"]:
        raise Wrong(f"After the key, the reload started {starts} more times and ended with {states[-1]['gun']['loaded']} rounds.")
    return "The key for the view does nothing during a reload, and the reload ends once, with a full magazine."


@check("walk-through-companion", fault=instead("teammate", 0))
def walk(game, kit):
    """Somebody stands in the way as a companion, and the player walks two seconds straight ahead."""
    who = someone(game)
    game.ready(OPEN)
    game.run(f'{who}.cf "Actor.SetPlayerTeammate" {asked["teammate"]} 0 0', f'{who}.cf "Actor.SetRestrained" 1',
             f"{who}.moveto player", f"{who}.setpos x {HOME[0] + 150}", f"{who}.setpos y {HOME[1]}", "!wait 1.5")
    start = game.number(f"{who}.getpos x")
    game.ready(OPEN)
    game.run("!press Forward 2", "!wait 2.5")
    place, end = game.state()["place"], game.number(f"{who}.getpos x")
    game.run(f'{who}.cf "Actor.SetRestrained" 0', f'{who}.cf "Actor.SetPlayerTeammate" 0 0 0')
    if place[0] < HOME[0] + 220 or abs(place[1] - HOME[1]) > 15 or abs(end - start) > 15:
        raise Wrong(f"The player went {place[0] - HOME[0]:.0f} ahead and {place[1] - HOME[1]:.0f} aside, and the companion 150 ahead moved by {end - start:.0f}.")
    return f"The player walks straight through a companion, {place[0] - HOME[0]:.0f} units in two seconds."


@check("stray-hit", fault=instead("forgiven", 0))
def stray(game, kit):
    """One shot at somebody neutral. Friends forgive hits only in a fight, so this allows them in peace too."""
    m4(game)
    who = someone(game)
    try:
        game.run(f"setgs iFriendHitNonCombatAllowed {asked['forgiven']}", f"{who}.setav health 1000", "!wait 0.5")
        hits, _ = game.shoot(who, 1)
        game.run("!wait 2")
        angry = next((a["combat"] for a in game.actors() if a["id"] == who), None)
    finally:
        game.run("setgs iFriendHitNonCombatAllowed 0")
    if not hits or angry is None:
        raise CantTell("the shot didn't hit")
    if angry:
        raise Wrong("Somebody neutral fights the player after a single hit.")
    return "Somebody neutral forgives a hit as a friend would."


@check("companion-carry-weight", left="Whether the number looks right in the trade menu.")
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
    return f"The trade menu shows {said[-1][0]} instead of FallUI's {said[-1][1]}."
