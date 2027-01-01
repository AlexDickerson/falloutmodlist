"""The worn rig (plugins/rig 0.2.0): magazines, aid and grenades in a fight, and its screen. Needs Magazines 0.5.0 and Field Inventory 0.9.0.

python check.py --file extra/rig.py ...

PrismaUI's pages don't get the keys of !press, so those go to the window of this copy, which stays in the background.
Set RIG_PICTURES to a folder to keep pictures of the screen."""
import contextlib
import ctypes
import functools
import os
import re
import threading
import time
from pathlib import Path

from checks import RIFLE_AMMO, SHOOTER, Wrong, check, in_mode, m4
from session import CantTell

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

PLUGIN = "IronManRig.esp"
SCAVENGER, PATROL, POUCH = (PLUGIN, "000800"), (PLUGIN, "000801"), (PLUGIN, "000803")
STIMPAK, MED_X = ("Fallout4.esm", "023736"), ("Fallout4.esm", "033779")
FRAG, MINE = ("Fallout4.esm", "0EEBED"), ("Fallout4.esm", "0E56C2")
LEFT, UP, RIGHT, DOWN, ESCAPE, E, H = 37, 38, 39, 40, 27, 69, 72
swap = {"rig": SCAVENGER, "deaf": False, "rest": False}        # what a fault changes
ENEMY_SPOT = (-541, 297, 0)         # in the test room, about 10 m from where the player stands


@contextlib.contextmanager
def better_rig(game, kit):
    swap["rig"] = PATROL
    try:
        yield
    finally:
        swap["rig"] = SCAVENGER


@contextlib.contextmanager
def deaf_page(game, kit):
    swap["deaf"] = True
    try:
        yield
    finally:
        swap["deaf"] = False


@contextlib.contextmanager
def rest_first(game, kit):
    """A pause before the last reload, in which the magazines are topped up."""
    swap["rest"] = True
    try:
        yield
    finally:
        swap["rest"] = False


@contextlib.contextmanager
def taken_off(game, kit):
    game.run(f"player.unequipitem {game.form(*SCAVENGER)}", "!wait 1")
    yield


# ---------------------------------------------------------------- the window of this copy
def pid(game):
    slot = str(game.slots.slot(game.claim, game.copy))      # before state(), because both take the same lock
    with game.slots.state() as (state, _):
        return state["games"][slot]["process"][0]


def window_tools():
    """pictures.py, only when it is needed: it brings the checks of parts_and_reloads.py along, and check.py would count them as this file's."""
    import pictures
    return pictures


def keys(game, *codes):
    user, window = ctypes.WinDLL("user32"), window_tools().window_of(pid(game))
    user.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    for code in codes:
        scan = user.MapVirtualKeyW(code, 0) << 16 | (1 << 24 if code in (37, 38, 39, 40) else 0)
        user.PostMessageW(window, 0x100, code, 1 | scan)
        time.sleep(0.06)
        user.PostMessageW(window, 0x101, code, 1 | scan | 0xC0000000)
        time.sleep(0.25)


def real_key(game, scan):
    """A key as the keyboard sends it, by its scan code (0x100 more for an extended key, such as an arrow), for the game's own
    Pip-Boy, which closes with neither !press nor keys(). The game's window comes to the front for it."""
    from ctypes import wintypes as w

    class Key(ctypes.Structure):
        _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

    class Input(ctypes.Structure):
        _fields_ = [("type", w.DWORD), ("key", Key), ("rest", ctypes.c_byte * 8)]
    user, window = ctypes.WinDLL("user32"), window_tools().window_of(pid(game))
    user.GetForegroundWindow.restype, user.SetForegroundWindow.argtypes = w.HWND, [w.HWND]
    user.keybd_event(0x12, 0, 0, 0)         # Windows lets a program change the window in front only after a key, here Alt
    user.SetForegroundWindow(window)
    user.keybd_event(0x12, 0, 2, 0)
    time.sleep(1)
    for flags in (8, 8 | 2):        # down and up
        if user.GetForegroundWindow() != window:
            raise CantTell("the game's window didn't come to the front, so no key was sent")
        if not user.SendInput(1, ctypes.byref(Input(1, Key(0, scan & 0xFF, flags | (scan >> 8 & 1), 0, 0))), ctypes.sizeof(Input)):
            raise CantTell("Windows didn't take the key")
        time.sleep(0.15)


def picture(game, name):
    broken = swap["rig"] != SCAVENGER or swap["deaf"] or swap["rest"]       # --prove runs each check again with a fault: keep the first pictures
    if (folder := os.environ.get("RIG_PICTURES")) and not broken:
        Path(folder).mkdir(parents=True, exist_ok=True)
        pictures = window_tools()
        pictures.save(pictures.steady(pid(game), 2)[0], Path(folder) / f"{name}.jpg")


@contextlib.contextmanager
def film(game, name):
    """About eight small pictures a second, named by the time in milliseconds."""
    folder = os.environ.get("RIG_PICTURES")
    if not folder or swap["rest"]:
        yield
        return
    out, tools, process, stop, start = Path(folder) / name, window_tools(), pid(game), threading.Event(), time.time()
    out.mkdir(parents=True, exist_ok=True)

    def shoot():
        while not stop.wait(0.03):
            image, at = tools.take(process), time.time() - start
            image.resize((image.width * 540 // image.height, 540)).save(out / f"{at * 1000:06.0f}.jpg", quality=85)
    camera = threading.Thread(target=shoot, daemon=True)
    camera.start()
    try:
        yield
    finally:
        stop.set()
        camera.join(5)


# ---------------------------------------------------------------- what Rig says
def said(game, pattern, since=0):
    return re.findall(pattern, (game.log("Rig") or "")[since:])


def length(game):
    return len(game.log("Rig") or "")


def screen(game):
    """What the screen was last sent, from the log: the pouches, the aid in the pouches, spare and added ones."""
    sent = said(game, r"sent \d+ bytes: (.*)")
    if not sent:
        raise CantTell("Rig sent nothing to its screen")
    pouches, spare, added = (re.search(p, sent[-1]) for p in (r'"pouches":\[([\d,]*)\]', r'"spare":(\d+)', r'"added":(\d+)'))
    aid = re.search(r'"aid":\[(.*?)\],"left"', sent[-1])
    return {"pouches": pouches[1], "aid": aid[1], "spare": int(spare[1]), "added": int(added[1])}


def outfit(game, *more):
    """Only the rig, the M4A1 in primary slot 1, its ammo, and what is asked for."""
    rig = game.form(*swap["rig"])
    game.run("player.unequipall", "player.removeallitems", "!wait 1", f"player.additem {rig} 1", *(f"player.additem {game.form(*i)} {n}" for i, n in more), "!wait 0.5",
             f"player.equipitem {rig}", "!wait 1")
    since = len(game.log("FieldInventory") or "")
    m4(game)
    if not re.search(r"now equipped.*from slot 0", (game.log("FieldInventory") or "")[since:]):
        # The guns of earlier checks keep their slots until a save loads without them. Then the M4A1 gets the first one.
        gun = game.form("mwiim4.esp", "000001")
        game.run(f"player.unequipitem {gun}", f"player.removeitem {gun} 1", "!wait 1")
        game.reload()
        m4(game)
    game.reload()       # the inventory panel gives the gun in hand its slot when a save loads
    game.run("!wait 1")
    if not game.number(f"player.getequipped {rig}"):
        raise Wrong("The player doesn't wear the rig.")


def alone(run):
    """The room's people hear shots and fight the player, and the rig is locked in a fight. So they are away meanwhile."""
    @functools.wraps(run)
    def check_alone(game, kit):
        people = [a["id"] for a in game.actors()]
        game.run(*(f"{p}.disable" for p in people), "!wait 2")
        try:
            return run(game, kit)
        finally:
            game.run(*(f"{p}.enable" for p in people), "!wait 1")
    return check_alone


@contextlib.contextmanager
def fight(game, held=False):
    """An enemy who keeps the player in combat. The room's own actors are away for so long.

    Taking the enemy's things doesn't stop it shooting, and a hit can break off a reload. Where a check times one, `held`
    turns combat AI off and puts the enemy at a distance: the fight stays, and nothing happens to the player."""
    since, before = length(game), [a["id"] for a in game.actors()]
    new, ai_off = [], False
    try:
        game.run(*(f"{a}.disable" for a in before), "player.modav health 20000")
        if held:
            if "is off" not in game.run("tcai")[0].lower():     # a toggle, so the answer says which way it went
                game.run("tcai")
            ai_off = True
        game.run(f"player.placeatme {game.form(*SHOOTER)} 1", "!wait 1")
        new = [a["id"] for a in game.actors() if a["id"] not in before]
        if not new:
            raise CantTell("no enemy appeared")
        if held:
            game.run(*(f"{new[0]}.setpos {axis} {at}" for axis, at in zip("xyz", ENEMY_SPOT)))
        game.run(f"{new[0]}.removefromallfactions", f"{new[0]}.removeallitems", f"{new[0]}.setav confidence 4", f"{new[0]}.setav health 5000", f"{new[0]}.startcombat player")
        for _ in range(20):
            game.run("!wait 0.5")
            if said(game, "fight started", since):
                break
        else:
            raise CantTell("no fight started in 10 seconds")
        yield
    finally:
        if ai_off:
            game.run("tcai")
        game.run(*(f"{e}.disable" for e in new), "player.resethealth", "player.modav health -20000", "player.resethealth", *(f"{a}.enable" for a in before), "!wait 2")


@contextlib.contextmanager
def panel(game):
    """The inventory panel, which lists the M4A1, the rig, the ammo in one or two rows, and then the aid by name."""
    game.run("!press Pipboy", "!wait 1.5")
    if not game.state()["paused"]:
        raise CantTell("the inventory panel didn't open")
    try:
        yield
    finally:
        keys(game, ESCAPE)
        game.run("!wait 1")


# ---------------------------------------------------------------- the checks
# First, because it needs a character who never had a rig: outfit() gives one. A rig that was taken off isn't given again.
@check("rig-given", fault=taken_off, fresh=True)
def given(game, kit):
    """A new character with a gun gets the first rig and wears it."""
    m4(game)
    game.reload()
    game.run("!wait 2")
    if not game.number(f"player.getequipped {game.form(*SCAVENGER)}"):
        raise Wrong("A character with a gun doesn't get the first rig.")
    return "A character with a gun gets the Scavenger's chest rig and wears it."


@check("rig-magazines", fault=better_rig)
@alone
def magazines(game, kit):
    outfit(game)
    gun = game.form("mwiim4.esp", "000001")
    game.run(f"player.unequipitem {gun}", "!wait 2")      # Magazines logs a gun when it is taken in hand
    m4(game)
    game.run("!wait 1")
    shown = re.findall(r"in hand: .*?(\d+) magazines shown", game.log("Magazines") or "")
    if not shown:
        raise CantTell("Magazines logged no count")
    if shown[-1] != "2":
        raise Wrong(f"The Scavenger's chest rig has two pouches for primary 1, but the M4A1 shows {shown[-1]} spare magazines.")
    game.run(f"player.unequipitem {game.form(*swap['rig'])}", f"player.unequipitem {gun}", "!wait 2")
    m4(game)
    game.run("!wait 1")
    bare = re.findall(r"in hand: .*?(\d+) magazines shown", game.log("Magazines"))[-1]
    if bare != "1":
        raise Wrong(f"Without a rig, the M4A1 shows {bare} spare magazines instead of 1.")
    return "The M4A1 has 2 spare magazines with the Scavenger's chest rig and 1 without a rig."


def shoot_empty(game):
    for _ in range(40):
        if (left := game.state()["gun"]["loaded"]) == 0:
            return
        in_mode(game, "full auto" if left > 3 else "semi")
        game.shots(min(1.5, left / 12) if left > 3 else 0.1)
    raise CantTell(f"the gun was never empty, it still has {left} rounds")


def empty_reload(game, name, seconds):
    """Seconds from the key until an empty gun is loaded, and whether it went down in between."""
    with film(game, name):
        states = game.watch(seconds, every=0.1, first=("!press ReadyWeapon",))
    loaded = [s["time"] for s in states if s["gun"] and s["gun"]["loaded"]]
    if not loaded:
        raise Wrong("The gun is still empty after the reload: drawn " + " ".join(str(int(s["drawn"])) for s in states)
                    + ", gun states " + " ".join(str(s["gun_state"]) for s in states))
    return loaded[0] - states[0]["time"], not all(s["drawn"] for s in states)


@contextlib.contextmanager
def spend_chamber(game, kit):
    swap["spend_chamber"] = True
    try:
        yield
    finally:
        swap.pop("spend_chamber")


@check("rig-chamber", fault=spend_chamber,
       left="Check the 31 counter, 30-round window, rig icons and refusal line. Repeat with the MCM switch off.")
@alone
def chamber(game, kit):
    """A fresh M4 has 30. Keep one in the chamber and return just the other rounds to the two pouches."""
    outfit(game)
    in_mode(game, "semi")
    ammo = game.form(*RIFLE_AMMO)

    def loaded():
        return game.state()["gun"]["loaded"]

    if loaded() != 30:
        raise CantTell("need a fresh 30-round M4")
    with fight(game, held=True):
        before = game.number(f"player.getitemcount {ammo}")
        since = len(game.log("Magazines") or "")
        with film(game, "chamber"):
            game.run("!press ReadyWeapon", "!wait 4")
            if swap.get("spend_chamber"):
                game.shots()
            if loaded() != 31 or game.number(f"player.getitemcount {ammo}") != before:
                raise Wrong("Reloading at 30 should leave 31 loaded and the same total ammo.")
            game.run("!press ReadyWeapon", "!wait 4")
        if loaded() != 31 or len(re.findall("reloaded:", game.log("Magazines")[since:])) != 1:
            raise Wrong("At 31 the key should leave both spares alone.")
        for _ in range(19):
            game.settle()
            game.shots()
        if loaded() != 12:
            raise CantTell("could not reach 12 in semi-auto")
        game.run("!press ReadyWeapon", "!wait 4")
        swaps = re.findall(r"reloaded: .*spares (.*)", game.log("Magazines")[since:])
        if not swaps or sorted(map(int, re.findall(r"(\d+) of ", swaps[-1]))) != [11, 29]:
            raise Wrong(f"Expected spares of 11 and 29, saw {swaps}.")
        if loaded() != 31 or game.number(f"player.getitemcount {ammo}") != before - 19:
            raise Wrong("After 19 shots and a reload only the shots should be missing.")
    game.run("!wait 7")
    game.reload()
    if loaded() != 31:
        raise Wrong("The chambered round disappeared after peace or save/load.")
    return "The M4 held 31 with spares of 11 and 29. Only the 19 shots left inventory."


@check("rig-slow-reload", fault=rest_first, left="Watch one: does the pause feel right, and do the hands look right?")
def slow_reload(game, kit):
    """Two spare magazines, then none, then a pause that fills them again. In a fight, because 5 quiet seconds fill them too."""
    outfit(game)
    found = []
    with fight(game, held=True):
        since = len(game.log("Magazines") or "")
        for name in "reload-1", "reload-2":
            shoot_empty(game)
            found.append(empty_reload(game, name, 4))
        shoot_empty(game)
        topped_up = "topped up" in game.log("Magazines")[since:]
        if not swap["rest"]:
            found.append(empty_reload(game, "reload-slow", 14))
    if topped_up:
        raise CantTell("the fight was interrupted, so the magazines were topped up before the last reload")
    if swap["rest"]:
        game.run("!wait 7")
        found.append(empty_reload(game, "reload-slow", 14))
    shoot_empty(game)
    game.run("!wait 7")
    found.append(empty_reload(game, "reload-after", 5))
    times, down = zip(*found)
    said = "{:.1f} s and {:.1f} s with a spare magazine, {:.1f} s without one, and {:.1f} s after a pause".format(*times)
    if down != (False, False, True, False):
        raise Wrong(f"Only without a spare magazine should the gun go down first, but it did in {down}. Loaded after {said}.")
    if not 2.6 <= times[2] / times[0] <= 3.8 or any(abs(times[i] / times[0] - 1) > 0.15 for i in (1, 3)):
        raise Wrong(f"Only the reload without a spare magazine should take about 3 times as long, but the M4A1 needs {said}.")
    return f"An empty M4A1 is loaded after {said}. Without one, the gun goes down first."


@contextlib.contextmanager
def fresh_magazines(game, kit):
    """A pause before the last press, in which the spares are topped up."""
    swap["rest"] = True
    try:
        yield
    finally:
        swap["rest"] = False


@check("rig-reload-refused", fault=fresh_magazines, left="Refuse one reload: does the blinking make clear why nothing happens?")
@alone
def refused(game, kit):
    """The key swaps nothing while no spare is fuller, and says so. Two spares: the third reload after single shots.
    In a fight, because 5 quiet seconds fill the magazines, and a loaded PC can take that long between two shots."""
    def shoot():
        """A slow game can still be reloading when the trigger is pulled, and then nothing is fired."""
        game.settle()
        full = game.state()["gun"]["loaded"]
        game.shots()
        if game.state()["gun"]["loaded"] >= full:
            raise CantTell("a pull of the trigger fired nothing")

    outfit(game)
    in_mode(game, "semi")
    with contextlib.nullcontext() if swap["rest"] else fight(game):      # the fault needs the pause to fill them
        for _ in range(2):
            shoot()
            game.run("!press ReadyWeapon", "!wait 3")
        shoot()
        if swap["rest"]:
            game.run("!wait 7")
        since, before = len(game.log("Magazines") or ""), game.state()["gun"]["loaded"]
        with film(game, "refused"):
            game.run("!press ReadyWeapon", "!wait 3")
        after = game.state()
        told = re.findall(r"reload refused: (.*)", game.log("Magazines")[since:])
        if after["gun"]["loaded"] != before or not after["drawn"] or not told:
            raise Wrong(f"With no fuller spare, the reload key should swap nothing and say why, but the M4A1 went from {before} to {after['gun']['loaded']} rounds"
                        f" and Magazines logged {told or 'no refusal'}.")
    return f"With no fuller spare, the reload key swaps nothing, and the magazine icons show why ({told[-1]})."


@check("rig-aid", fault=better_rig)
def aid(game, kit):
    last = [DOWN] * 9                                   # the last rows are Med-X, which no pouch holds, and Stimpaks
    outfit(game, (STIMPAK, 5), (MED_X, 2))
    since = length(game)
    with fight(game):
        game.run("player.damageav health 5000", "!wait 0.5")
        with panel(game):
            keys(game, *last, UP, E)                    # Med-X
            game.run("!wait 0.5")
            keys(game, DOWN, E, E)                      # two Stimpaks, but the game is paused and takes one at a time
            picture(game, "refused")
        with panel(game):
            keys(game, *last, E)                        # the second one on the rig
        with panel(game):
            keys(game, *last, E)                        # the rig is empty
            picture(game, "none-left")
        used = said(game, r"use ([0-9A-F]{8}) in a fight: (allowed|refused)(?:, (.*))?", since)
        left = [int(game.number(f"player.getitemcount {game.form(*i)}")) for i in (STIMPAK, MED_X)]
        game.run("!press 72", "!wait 1.5")
        picture(game, "in-a-fight")
        keys(game, ESCAPE)
        game.run("!wait 1")
    if not used:
        raise CantTell("no aid was used: the keys didn't reach the panel")
    answers, reasons = [a for _, a, _ in used], [why.strip() for _, _, why in used]
    if (lost := answers.count("allowed") - (5 - left[0])) > 0:      # about 1 fight in 15, also with Rig 0.2.0; see stimpak_uses.py
        raise CantTell(f"the game accepted {lost} Stimpak{'s' if lost > 1 else ''} and didn't use it up, so the rig rightly allowed another")
    if answers != ["refused", "allowed", "refused", "allowed", "refused"] or left != [3, 2]:
        raise Wrong(f"In a fight, Med-X, two Stimpaks at once and then two more, one by one, gave {answers}, and {left[0]} of 5 Stimpaks and {left[1]} of 2 Med-X are left.")
    if (reasons[2], reasons[4]) != ("One Stimpak at a time.", "No Stimpak left on your rig."):
        raise Wrong(f"The refused Stimpaks gave the reasons \"{reasons[2]}\" and \"{reasons[4]}\".")
    game.run("!wait 7")
    if not said(game, "fight over", since):
        raise Wrong("Seven seconds after the enemy was gone, the rig wasn't refilled.")
    with panel(game):
        keys(game, *last, E)
        game.run("!wait 1")
    after = int(game.number(f"player.getitemcount {game.form(*STIMPAK)}"))
    if after != 2:
        raise Wrong(f"After the fight a Stimpak from the backpack can't be used: {after} are left instead of 2.")
    return "In a fight, two of five Stimpaks could be used, one at a time. Med-X, a second Stimpak at once and a third one were refused, and afterwards everything works again."


@check("rig-grenades", fault=better_rig)
def grenades(game, kit):
    """A grenade, a mine and another grenade: the rig counts them together. The enemy and the player have health enough for all."""
    outfit(game, (FRAG, 3), (MINE, 3))
    kinds = [game.form(*FRAG), game.form(*MINE)]
    m4(game)            # the gun is down after the load in outfit(), and then the throw key throws nothing

    def carried():
        return sum(int(game.number(f"player.getitemcount {k}")) for k in kinds)

    def throw(kind):
        game.run(f"player.equipitem {kind}", "!wait 1.5")
        if not game.state()["drawn"]:
            raise CantTell("the gun was down, and then the throw key throws nothing")
        before = carried()
        game.run("!press Melee 1.2", "!wait 4")
        return before - carried()

    since = length(game)
    with fight(game):
        thrown = [throw(kinds[0]), throw(kinds[1]), throw(kinds[0])]
        answers = said(game, r"throw [0-9A-F]{8} in a fight: (allowed|refused)", since)
        game.run("!press Melee 1.2", "!wait 1.6")
        picture(game, "no-grenade-left")
        game.run("!press 72", "!wait 1.5")
        picture(game, "grenades-in-a-fight")
        keys(game, ESCAPE)
        game.run("!wait 1")
    for _ in range(20):
        game.run("!wait 2")
        if said(game, "fight over", since):
            break
    else:
        raise CantTell("the fight didn't end in 40 seconds after the enemy was gone")
    m4(game)
    after = throw(kinds[0])
    if not thrown[0]:
        raise CantTell(f"no grenade was thrown at all, and Rig logged {answers or 'no question'}")
    if thrown != [1, 1, 0] or answers != ["allowed", "allowed", "refused"]:
        raise Wrong(f"The Scavenger's chest rig holds two grenades, but a grenade, a mine and a grenade in one fight threw {thrown}, and Rig answered {answers}.")
    if after != 1:
        raise Wrong(f"After the fight, the throw key threw {after} grenades instead of 1.")
    return "In a fight, a grenade and a mine could be thrown and the next grenade was refused. After the fight it could be thrown."


@check("rig-screen", fault=deaf_page)
@alone
def the_screen(game, kit):
    outfit(game, (STIMPAK, 5), (MED_X, 2), (POUCH, 1), (PATROL, 1))
    game.run("!press 72", "!wait 1.5")
    if not game.state()["paused"]:
        raise Wrong("H doesn't open the rig screen.")
    press = (lambda *codes: None) if swap["deaf"] else (lambda *codes: keys(game, *codes))
    try:
        first = screen(game)
        picture(game, "screen")
        press(*[LEFT] * 9, RIGHT, RIGHT, RIGHT, DOWN, E)        # past the rig, the Stimpaks and the grenades to the consumable pouch: Med-X
        picture(game, "consumable")
        press(RIGHT, DOWN, DOWN, E)             # the first magazine pouch: primary 2, after both kinds of ammo for primary 1
        press(RIGHT, RIGHT, RIGHT, RIGHT, E)    # the free place: a magazine pouch
        game.run("!wait 1")
        picture(game, "pouch-added")
        now = screen(game)
        press(82)                               # and off again
        game.run("!wait 1")
        off = screen(game)
    finally:
        keys(game, ESCAPE)
        game.run("!wait 1")
    if game.state()["paused"]:
        raise Wrong("Escape doesn't close the rig screen.")
    if (first["pouches"], first["aid"], first["spare"]) != ("1,1,2,3", "null", 1):
        raise Wrong(f"The screen starts with {first}.")
    if now["pouches"] != "2,1,2,3,1" or "Med-X" not in now["aid"] or (now["spare"], now["added"]) != (0, 1):
        raise Wrong(f"After choosing Med-X, primary 2 for the first pouch and adding a pouch, the screen has {now}.")
    if off["pouches"] != "2,1,2,3" or (off["spare"], off["added"]) != (1, 0):
        raise Wrong(f"After taking the added pouch off, the screen has {off}.")
    game.reload()
    game.run("!press 72", "!wait 1.5")
    saved = screen(game)
    press(*[LEFT] * 9, RIGHT, RIGHT, RIGHT, UP, E, RIGHT, UP, UP, E)       # as it was
    keys(game, ESCAPE)
    game.run("!wait 1")
    if saved["pouches"] != "2,1,2,3" or "Med-X" not in saved["aid"]:
        raise Wrong(f"After loading a save, the screen has {saved}.")
    return "H opens the screen. Pouches can be assigned, filled, added and taken off, and a loaded save keeps the setup."


@check("rig-panel-key", fault=deaf_page)
@alone
def panel_key(game, kit):
    """H in the inventory panel goes to the panel's Rig tab, which replaces the separate rig screen."""
    outfit(game)
    since = length(game)
    tab = lambda: len(re.findall(r"sent rig: \d+ bytes", game.log("FieldInventory") or ""))
    with panel(game):
        picture(game, "inventory-panel")
        before = tab()
        if not swap["deaf"]:
            keys(game, H)
        game.run("!wait 2")
        shown = tab() > before
        screen_too = bool(said(game, r"\bopened", since))
        picture(game, "from-the-panel")
    if not shown:
        raise Wrong("H in the inventory panel doesn't go to its Rig tab.")
    if screen_too:
        raise Wrong("H in the inventory panel opened the separate rig screen besides the Rig tab.")
    return "H in the inventory panel goes to its Rig tab."
