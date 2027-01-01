"""The Castle memory: makes its prepared save, then plays it with the Memories plugin.

python check.py --file extra/memory_castle.py --list changes.json --no-ui --only memory-castle-make ...

changes.json adds the folder IronManMemories from the build. CASTLE_DIR is a folder for the finished save, which stays out of the
public repo because it holds the game's own data. The other checks take the save from there. CASTLE_SEX is nate (or nothing) or nora."""
import contextlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

from checks import M4, RIFLE_AMMO, ROOM, Wrong, check
from session import CantTell

sys.path.insert(0, str(Path(__file__).parent))
import memory_trip as trip                      # noqa: E402
from memory_look import CAPS, snapshot          # noqa: E402

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

F = "Fallout4.esm"
MIN02, DN133 = (F, "03A457"), (F, "0AE9A7")
QUEEN, PRESTON = "001184F1", "0001A4D7"
AMBUSHER = "0012BABA"                           # a mirelurk that sometimes walks up to the Minutemen and kills some. The quest gets by without it
START, HEADING = (45600, -43900), 135           # behind the Minutemen, looking at the fort
COURTYARD = 48087, -46758, 834
AWAY = 10500                                    # past the edge in castle.ini
MUSKET, SHOTGUN = (F, "01DACF"), (F, "14831C")
GEAR = {MUSKET: 1, (F, "0C1897"): 150, SHOTGUN: 1, (F, "01F673"): 60, (F, "10C3C6"): 6, (F, "0E56C2"): 4, (F, "023736"): 12}
WORN = (F, "01EED7"), (F, "11D3C3"), (F, "11D3C7"), (F, "11D3C6"), (F, "11D3C5"), (F, "11D3C4")      # vault suit and combat armor
LEVEL = 15
SQUAD, SQUAD_NEAR = ("Preston Garvey", "Minuteman"), 2000
INI = Path(__file__).resolve().parents[3] / "f4se/plugins/memories/data/IronManMemories/F4SE/Plugins/IronManMemories/castle.ini"


def memory():
    return f"castle-{os.environ.get('CASTLE_SEX', 'nate')}"


def store():
    return Path(os.environ["CASTLE_DIR"])


def note(name, what):
    (store() / f"{memory()}-{name}.json").write_text(json.dumps(what, indent=1), encoding="utf-8")


def done(game, quest, stage):
    return game.number(f"getstagedone {game.form(*quest)} {stage}") == 1


def wait_for(game, quest, stage, seconds):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if done(game, quest, stage):
            return round(time.monotonic() - start)
        game.run("!wait 2")
    raise Wrong(f"Stage {stage} of {quest[1]} didn't come within {seconds} s. Min02 is at {game.number(f'getstage {game.form(*MIN02)}'):g}, "
                f"DN133 at {game.number(f'getstage {game.form(*DN133)}'):g}. Log: {(game.log('IronManMemories') or 'none')[-1500:]}")


def picture(game, path):
    """What the player sees at the start, for a person to judge. A picture that can't be taken doesn't stop the save."""
    try:
        from pictures import take
        slot = str(game.slots.slot(game.claim, game.copy))
        with game.slots.state() as (state, _):
            pid = state["games"][slot]["process"][0]
        take(pid).save(path)
        return str(path)
    except Exception as error:
        return f"none: {error}"


@check("memory-castle-make", last=True, group="castle")
def make(game, kit):
    game.run(f"player.unequipitem {game.form(*M4)}", "!wait 2", "player.removeallitems", "!wait 1")
    if game.number("player.getissex female") != (os.environ.get("CASTLE_SEX") == "nora"):
        game.run("player.sexchange", "!wait 3")
    game.run(f"player.setlevel {LEVEL}", *(f"player.additem {game.form(*item)} {count}" for item, count in GEAR.items()))
    for item in WORN:
        game.run(f"player.additem {game.form(*item)} 1", f"player.equipitem {game.form(*item)}", "!wait 0.5")
    quest = game.form(*MIN02)
    game.run("tgm", "set gamehour to 8", "coc TheCastleExt", "!wait 20", f"player.setpos x {START[0]}", f"player.setpos y {START[1]}", "!wait 5",
             f"startquest {quest}", "!wait 5")
    for stage in (50, 70, 100, 150):
        game.run(f"setstage {quest} {stage}", *([f"{AMBUSHER}.kill"] if stage == 150 else []), "!wait 5")
    if game.number(f"{AMBUSHER}.getdead") != 1:
        raise CantTell("The mirelurk on the Minutemen's way couldn't be killed, so they would run into it.")
    walk = []       # where the four are while they walk, to see who gets stuck or starts fighting
    begun = time.monotonic()
    while not done(game, MIN02, 170) and time.monotonic() - begun < 300:
        walk.append([round(time.monotonic() - begun), [{k: a.get(k) for k in ("name", "distance", "combat", "dead", "loaded")}
                     for a in game.actors() if a["name"] in SQUAD]])
        note("walk", walk)
        game.run("!wait 10")
    wait_for(game, MIN02, 170, 5)
    waited = round(time.monotonic() - begun)        # what the Minutemen took to walk to their places
    height = game.number(f"{PRESTON}.getpos z")
    game.run(f"player.setpos z {height + 100:g}", f"player.setpos x {START[0]}", f"player.setpos y {START[1]}", f"player.setangle z {HEADING}", "!wait 5",
             "set gamehour to 8", "tgm", "!wait 3")
    if done(game, MIN02, 200):
        raise Wrong("The attack has already begun, so the start is too close to the fort.")
    # The memory starts with the musket in hand, seen in first person
    game.run(f"player.equipitem {game.form(*MUSKET)}", "!wait 2", 'cgf "Game.ForceFirstPerson"', "!wait 1")
    if not game.state()["drawn"]:
        game.run("!press ReadyWeapon", "!wait 4")
    look = {"seconds to stage 170": waited, "state": game.state(), "actors": game.actors(), "gear": {i[1]: game.number(f"player.getitemcount {game.form(*i)}") for i in [*GEAR, *WORN]}}
    look["picture"] = picture(game, store() / f"{memory()}-start.png")
    game.run('cgf "Game.ForceThirdPerson"', "!wait 2")      # the clothes can't be seen in first person
    look["picture in third person"] = picture(game, store() / f"{memory()}-third.png")
    game.run('cgf "Game.ForceFirstPerson"', "!wait 2")
    note("made", look)
    # A fight on their way can leave them dead or far off, while the quest goes on as if nothing happened
    squad = [actor for actor in look["actors"] if actor["name"] in SQUAD]
    fit = [actor for actor in squad if not actor["dead"] and not actor["combat"] and actor["distance"] < SQUAD_NEAR]
    if len(fit) < 4 or "Preston Garvey" not in [actor["name"] for actor in fit]:
        raise Wrong("The Minutemen aren't ready at the start, so nothing is saved. Make it again. They are: "
                    + "; ".join(f"{a['name']}, {a['distance']:.0f} away{', dead' if a['dead'] else ''}{', fighting' if a['combat'] else ''}" for a in squad))
    game.run(f"save {memory()}", "!wait 8")
    for end in (".fos", ".f4se"):
        made = game.saves() / f"{memory()}{end}"
        if not made.exists():
            raise CantTell(f"the game wrote no {made}")
        shutil.copyfile(made, store() / made.name)
        made.unlink()
    game.run(f"coc {ROOM}", "!wait 10")      # where the checks that enter the memory start from
    return f"Saved at stage 170, {[round(v) for v in look['state']['place']]}, after {waited} s of the Minutemen walking."


def begin(game):
    """The player's own game with a rifle, then into the memory."""
    trip.call(game, "Leave")
    game.slots.sleep(10)
    trip.until(game, lambda s: True, "Leaving an open memory")
    prepared = trip.folder(game) / "prepared"
    prepared.mkdir(exist_ok=True)
    for end in (".fos", ".f4se"):
        shutil.copyfile(store() / f"{memory()}{end}", prepared / f"{memory()}{end}")
    shutil.copyfile(INI, prepared / f"{memory()}.ini")
    game.run("player.removeallitems", "!wait 1")
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.settle()
    game.run(f"player.additem {game.form(*CAPS)} 23", "!wait 0.5")
    game.reload()
    before = snapshot(game)
    trip.call(game, "Enter", memory())
    musket, rifle = game.form(*MUSKET), game.form(*M4)
    seconds = trip.until(game, lambda s: game.number(f"player.getitemcount {musket}") == 1 and not game.number(f"player.getitemcount {rifle}"),
                         "Entering the memory")
    if not done(game, MIN02, 170) or done(game, MIN02, 200):
        raise Wrong(f"The memory begins at the wrong stage: {game.number(f'getstage {game.form(*MIN02)}'):g}")
    return before, seconds


def end(game, before, more):
    trip.home(game, None)
    game.run("!wait 5")
    trip.same(before, snapshot(game), more)


def attack(game):
    before, seconds = begin(game)
    seen = {"seconds to enter": seconds}
    game.run("tim", f"player.setpos z {COURTYARD[2] + 60}", f"player.setpos x {COURTYARD[0]}", f"player.setpos y {COURTYARD[1]}", "!wait 5")
    seen["200 after"] = wait_for(game, MIN02, 200, 30)
    start = time.monotonic()
    while not done(game, MIN02, 250) and time.monotonic() - start < 180:
        for actor in game.actors():
            if not actor["dead"] and actor["id"] != QUEEN and game.number(f"{actor['id']}.ishostiletoactor player") == 1:
                game.run(f"{actor['id']}.kill player")
        game.run("!wait 3")
    seen["250 after"] = wait_for(game, MIN02, 250, 5)
    seen["260 after"] = wait_for(game, MIN02, 260, 120)
    seen["DN133 400 after"] = wait_for(game, DN133, 400, 120)
    seen["301 after"] = wait_for(game, MIN02, 301, 60)
    note("played", seen)

    # The plugin goes home 10 s after the Queen's death. Then the stage is gone with the memory, so its log counts too
    ended = lambda: (game.log("IronManMemories") or "").count("the scene is finished")
    earlier = ended()
    dead = lambda: ended() > earlier or done(game, MIN02, 400) or ended() > earlier
    game.hold(game.form(*SHOTGUN))
    start, shots = time.monotonic(), 0
    while time.monotonic() - start < 240 and not dead():
        queen = next((a for a in game.actors() if a["id"] == QUEEN), None)
        if not queen or queen["distance"] > 1500:
            game.run(f"player.moveto {QUEEN} 900 0 200", "!wait 2")
            continue
        seen.setdefault("Queen's health", []).append(queen.get("health"))
        seen.setdefault("Queen in combat, her distance, the player's health", []).append(
            [queen.get("combat"), queen.get("distance"), game.state().get("health")])
        x, y = game.state()["place"][:2]
        seen["farthest from the edge's center"] = max(seen.get("farthest from the edge's center", 0), round(((x - 47600) ** 2 + (y + 46700) ** 2) ** 0.5))
        if ended() > earlier:
            break
        try:
            shots += len(game.shoot(QUEEN, 5)[0]) and 5
        except CantTell as error:
            seen.setdefault("trouble while shooting", []).append(str(error))
            game.run("!wait 2")
    seen |= {"seconds of fighting": round(time.monotonic() - start), "shots": shots, "killed by": "the player's guns or the Minutemen"}
    if not dead():
        seen["killed by"] = "a command, the fight took too long"
        game.run(f"{QUEEN}.kill player")
        wait_for(game, MIN02, 400, 30)
    note("played", seen)
    end(game, before, trip.REWARD)
    return f"Played to the Queen's death and back with the reward. {json.dumps(seen)}"


@check("memory-castle-play", last=True, group="castle")
def play(game, kit):
    """The whole attack. The check kills the mirelurks in the courtyard by command, then fights the Queen with the memory's own guns."""
    try:
        return attack(game)
    finally:
        with contextlib.suppress(CantTell):
            game.run("tim")     # loading a save doesn't switch it off, and the next check needs a player who can die


@check("memory-castle-death", last=True, group="castle")
def death(game, kit):
    before, _ = begin(game)
    game.run("player.kill")
    end(game, before, 0)
    if "the player died" not in (game.log("IronManMemories") or ""):
        raise Wrong("The player came back, but not through the plugin.")
    return "Dying in the memory leads back without a reward."


@check("memory-castle-edge", last=True, group="castle")
def edge(game, kit):
    before, _ = begin(game)
    game.run("tgm", f"player.setpos x {47600 - AWAY}", "!wait 1")
    try:
        end(game, before, 0)
    finally:
        with contextlib.suppress(CantTell):
            game.run("tgm")
    if "the player left the place" not in (game.log("IronManMemories") or ""):
        raise Wrong("The player came back, but not because of the edge.")
    return "Walking away from the Castle ends the memory without a reward."
