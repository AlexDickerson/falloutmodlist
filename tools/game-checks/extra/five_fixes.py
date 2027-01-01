"""PR 277: Muzzle Flash 0.1.2, Bullet Time 0.2.1, Reload Rounds 0.2.2 and the Handmade Gauss Rifle in power armor.

python check.py --file extra/five_fixes.py --list <new plugins, see below> --no-ui ...

bullet-time-toggle needs MCM\\Settings\\BulletTime.ini in the list, with [Controls] bToggle=1 and iKey=3 (G). It sends a real G,
only with this copy in front. Critical Hits 0.3.1 has no check here."""
import configparser
import contextlib
import ctypes
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import M4, Wrong, check, m4, wrong_item        # noqa: E402
from session import CantTell        # noqa: E402

GAUSS = "f4nvservicerifleredux.esp", "0009A4"
WINCHESTER = "[COD]BO6Erie.esp", "000001"
TIMES = 5
fault = {"on": False}


@contextlib.contextmanager
def broken(game, kit):
    """Each check leaves out what the plugin should react to."""
    fault["on"] = True
    try:
        yield
    finally:
        fault["on"] = False


def log(game, plugin):
    return (game.log(plugin) or "").splitlines()


@check("flash-redrawn", fault=broken)
def redrawn(game, kit):
    """Each new flash of a suppressed gun is dimmed again. The game makes one at the first shot after the gun is taken out."""
    import muzzle_flash as flash
    if errors := [line for line in log(game, "MuzzleFlash") if re.search(r"\berror\b|laid out", line, re.I)]:
        raise Wrong(f"The plugin is off: {errors[-1]}")
    first = flash.first_shot(game, flash.STANDARD_BARREL, flash.MUZZLES["Suppressor"])
    if first[0] != "Suppressor":
        raise CantTell(f"the gun counts as {first[0]}")
    gun, dimmed = game.form(*flash.GUN), []
    for _ in range(TIMES):
        if not fault["on"]:
            game.run(f"player.unequipitem {gun}", "!wait 2", f"player.equipitem {gun}", "!wait 2")
        for _ in range(3):
            if game.state()["drawn"]:
                break
            game.run("!press ReadyWeapon", "!wait 3")
        before = len(flash.SAID.findall(game.log("MuzzleFlash")))
        if not any(game.shots(0.1) >= 1 for _ in range(3)):
            raise CantTell("the gun doesn't fire after it was taken out again")
        dimmed.append([(d, float(light)) for _, d, _, _, _, light in flash.SAID.findall(game.log("MuzzleFlash"))[before:]])
    if any(d != [("Suppressor", first[4])] for d in dimmed):
        raise Wrong(f"Taken out again {TIMES} times, the suppressed gun's flash was set to {dimmed}, instead of once each time.")
    return f"The hooks are in. A suppressed gun taken out again {TIMES} times had its new flash dimmed to light {first[4]:g} each time."


@check("winchester-rounds", fault=broken)
def winchester(game, kit):
    """Seven of eight rounds missing: the loading part plays four times, which are three jumps."""
    gun = game.form(*WINCHESTER)
    game.run(f"player.additem {gun} 1", "!wait 0.5", f"player.equipitem {gun}", "!wait 2")
    held = game.state()["gun"]
    if not held or held["id"] != gun:
        raise CantTell("the Model 1895 isn't in hand")
    if held["capacity"] != 8:
        raise CantTell(f"this one holds {held['capacity']} rounds, so it has another magazine")
    jumps = lambda: [line for line in log(game, "ReloadRounds") if "rounds missing" in line]
    told = {}
    for missing, wanted in ((7, 3), (1, 0)):
        fired = 3 if fault["on"] else missing
        game.hold(gun, held["ammo"], 100)
        for _ in range(fired * 3):
            if game.state()["gun"]["loaded"] <= 8 - fired:
                break
            game.shots(0.1)
            game.settle()
        if (left := game.state()["gun"]["loaded"]) != 8 - fired:
            raise CantTell(f"{left} rounds are left after {fired} shots")
        before = len(jumps())
        game.run("!press ReadyWeapon", "!wait 14")
        told[missing] = len(jumps()) - before
        if game.state()["gun"]["loaded"] != 8:
            raise Wrong(f"The Model 1895 has {game.state()['gun']['loaded']} rounds after the reload.")
        if told[missing] != wanted:
            raise Wrong(f"With {fired} rounds missing, the loading part was repeated {told[missing]} times instead of {wanted}.")
    return f"With 7 rounds missing the loading part repeats {told[7]} times, with 1 missing {told[1]} times."


def toggle_setup(changes):
    paths = [Path(f) / "MCM" / "Settings" / "BulletTime.ini"
             for f in [*changes.get("add", ()), *changes.get("replace", {}).values()]]
    files = [p for p in paths if p.is_file()]
    ini = configparser.ConfigParser(interpolation=None)
    if len(files) == 1:
        ini.read(files, encoding="utf-8-sig")
    if ini.get("Controls", "bToggle", fallback=None) != "1" or ini.get("Controls", "iKey", fallback=None) != "3":
        raise CantTell(r"expected one isolated MCM\Settings\BulletTime.ini with [Controls] bToggle=1 and iKey=3")


def tap(user, window):
    if not window or user.GetForegroundWindow() != window:
        raise CantTell("the test copy is not in front, no G sent")
    user.keybd_event(0x47, 0x22, 0, 0)
    try:
        time.sleep(0.15)
    finally:
        user.keybd_event(0x47, 0x22, 2, 0)
    if user.GetForegroundWindow() != window:
        raise CantTell("the test copy lost focus during G")


@check("bullet-time-toggle", fault=broken, pc=True, alone=True)
def toggle(game, kit):
    """Every press changes it once: on, off, on, off."""
    import rig
    toggle_setup(game.slots.changes or {})
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = ctypes.c_void_p
    window = rig.window_tools().window_of(rig.pid(game))
    m4(game)
    game.set(actionpoints=500)
    said = lambda: [m for line in log(game, "BulletTime") for m in re.findall(r"\b(start|end): ", line)]
    before, seen = len(said()), []
    with ThreadPoolExecutor(max_workers=1) as worker:
        aim = worker.submit(game.run, "!press SecondaryAttack 20", "!wait 20")
        time.sleep(4)
        for press in range(4):
            if not (fault["on"] and press == 1):
                tap(user, window)
            time.sleep(2)
            seen.append(said()[before:])
        aim.result()
    wanted = ["start", "end"] * 2
    if seen != [wanted[:n] for n in range(1, 5)]:
        raise Wrong(f"Four presses of G while aiming gave {seen}.")
    return "While aiming, four presses of G gave start, end, start, end."


@check("gauss-in-power-armor", fault=wrong_item(GAUSS, M4))
def gauss(game, kit):
    import power_armor_guns as pa
    m4(game)
    with pa.in_suit(game):
        pa.expect(game, GAUSS, "Handmade Gauss Rifle", True, "In power armor")
        pa.expect(game, M4, "M4A1", False, "In power armor")
    return "In power armor the player can hold the Handmade Gauss Rifle, and still not the M4A1."
