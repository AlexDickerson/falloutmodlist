"""Engine Fixes keeps the four music stations from the Pip-Boy; radios in the world still play them.

Two runs, with lists that differ only in bPipboyMusic in the copy's own Data\\MCM\\Settings\\EngineFixes.ini:

python check.py --file extra/pipboy_music.py --only util-load,pipboy-music-off --list <setting 0> ...
python check.py --file extra/pipboy_music.py --only util-load,plugins,pipboy-music-on,pipboy-music-world,pipboy-music-receiver,pipboy-music-save --list <setting 1> ...

The first run shows that the check can see a station, and leaves a game saved while tuned to one. The second run loads it.
The save goes through a folder in the temp directory, or through PIPBOY_MUSIC_SAVE.

Not covered: whether a radio in the world can be heard. The checks read what the game gave its receiver, not the sound."""
import contextlib
import ctypes
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import Wrong, check     # noqa: E402
from session import CantTell        # noqa: E402

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

GAME = "Fallout4.esm"
# name, frequency, the transmitter's plugin and number, a radio that can be placed
STATIONS = (
    ("Diamond City Radio", 98.0, GAME, "01FA5B", (GAME, "082447")),
    ("Classical Radio", 91.0, GAME, "031C19", (GAME, "0CA89D")),
    ("Radio Freedom", 105.0, GAME, "09FF44", (GAME, "1642EE")),
    ("Nuka-World Radio", 106.5, "DLCNukaWorld.esm", "01D0B0", ("DLCNukaWorld.esm", "025B40")),
)
SHROUD = ("Silver Shroud Radio", 89.0, GAME, "02F519")     # a signal station, which the Pip-Boy keeps
SAVE = "PipboyMusicTuned"
# The quests that broadcast on the four stations. They don't run in the test room's new game, so nothing is on the air.
QUESTS = ("RadioDiamondCity", "RadioInstituteQuest", "MinutemenCentralQuest", "DLC04RadioQuest")
CARRY = Path(os.environ.get("PIPBOY_MUSIC_SAVE") or Path(tempfile.gettempdir()) / "pipboy_music_save")


# The console prints nothing for IsPlayerListening and friends unless it is open, so this reads what they read, from
# the game's own memory (Fallout4.exe 1.10.163). PLAYER holds the pointer to the Pip-Boy's receiver.
PLAYER, SIGNAL, TUNED, SWITCH = 0x5A6BE30, 0x48, 0x4C, 0x5C
MAP = 0x3789608        # reference handle -> receiver, one for each radio


def pid(game):
    slot = str(game.slots.slot(game.claim, game.copy))
    state = json.loads((game.slots.folder / "state.json").read_text(encoding="utf-8"))
    return state["games"][slot]["process"][0]


@contextlib.contextmanager
def memory(game):
    """Gives read(address, size) on the game's memory and the address the game is loaded at."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
    k.K32EnumProcessModulesEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k.OpenProcess(0x0410, False, pid(game))       # query and read only
    if not handle:
        raise CantTell("the game's memory couldn't be opened")

    def read(address, size):
        buffer = ctypes.create_string_buffer(size)
        if not k.ReadProcessMemory(handle, address, buffer, size, None):
            raise CantTell(f"the game's memory couldn't be read at {address:X}")
        return buffer.raw

    try:
        modules, needed = (ctypes.c_void_p * 1)(), wintypes.DWORD()
        if not k.K32EnumProcessModulesEx(handle, modules, ctypes.sizeof(modules), ctypes.byref(needed), 3):
            raise CantTell("the game's place in memory wasn't found")
        yield read, modules[0]
    finally:
        k.CloseHandle(handle)


def state_of(read, receiver):
    """(radio on, tuned frequency, signal frequency) of one receiver."""
    data = read(receiver, 0x60)
    return bool(data[SWITCH]), struct.unpack_from("<f", data, TUNED)[0], struct.unpack_from("<f", data, SIGNAL)[0]


def radio(game):
    """(radio on, tuned frequency, signal frequency) of the player's receiver."""
    with memory(game) as (read, base):
        receiver = struct.unpack("<Q", read(base + PLAYER, 8))[0]
        return state_of(read, receiver) if receiver else (False, 0.0, 0.0)


def receivers(game):
    """{reference handle: (radio on, tuned, signal)} of every receiver but the player's."""
    with memory(game) as (read, base):
        player = struct.unpack("<Q", read(base + PLAYER, 8))[0]
        size = struct.unpack("<I", read(base + MAP + 0x0C, 4))[0]
        entries = struct.unpack("<Q", read(base + MAP + 0x20, 8))[0]
        if not 0 < size <= 0x10000 or not entries:
            raise CantTell(f"the table of receivers doesn't look as expected (size {size})")
        found, seen_player = {}, False
        for handle, receiver, following in struct.iter_unpack("<I4xQQ", read(entries, size * 0x18)):
            if not following or not receiver:       # an empty place in the table
                continue
            if struct.unpack("<I", read(receiver + 0x38, 4))[0] != handle:
                raise CantTell("a receiver in the table doesn't carry its own handle, so the table was misread")
            if receiver == player:
                seen_player = True
            else:
                found[handle] = state_of(read, receiver)
        if not seen_player:
            raise CantTell("the player's receiver wasn't in the table, so the table was misread")
        return found


def settle(game, seconds=8):
    """Waits until the game answers again after a move to another place."""
    time.sleep(seconds)
    for _ in range(45):
        try:
            s = game.state()
        except (CantTell, ValueError):      # refused while it loads
            time.sleep(2)
            continue
        if not s["paused"] and "LoadingMenu" not in s["menus"]:
            game.run("!wait 5")
            return s
        time.sleep(2)
    raise CantTell("the game didn't finish loading")


def safe(game):
    said = game.run("tgm")[0]
    if "off" in said.lower():
        game.run("tgm")
    game.run("tcai")


def switch(game, wanted):
    """Stops unless the plugin's log says that the fix is off, or on, as this run needs."""
    line = f"{wanted}: no music stations on the Pip-Boy"
    if line not in (game.log("EngineFixes") or ""):
        raise CantTell(f"EngineFixes.log doesn't say '{line}', so this copy has the wrong setting")


def broadcast(game):
    """Puts the four stations on the air."""
    for name, frequency, plugin, number, _ in STATIONS:
        game.run(f"{game.form(plugin, number)}.enable")
    game.run(*(f"startquest {q}" for q in QUESTS), "!wait 15")
    # Radio Freedom also has to be switched on, as taking the Castle would, and its scene started.
    for command in ("cqf MinutemenCentralQuest TurnOnRadioStation", f"startscene {game.form(GAME, '09FF46')}"):
        print(f"    {command}: {game.run(command, '!wait 5')[0].strip()!r}")
    game.run("!wait 30")
    if stopped := [q for q in QUESTS if game.number(f"getqr {q}") != 1]:
        raise CantTell(f"these station quests don't run: {', '.join(stopped)}")


def tune(game, station):
    """Goes to the transmitter, switches the radio on and tunes it. Returns whether the player is listening."""
    name, frequency, plugin, number = station[:4]
    transmitter = game.form(plugin, number)
    game.run(f"{transmitter}.enable", f"player.moveto {transmitter}", "!wait 2")
    settle(game)
    game.run('cgf "Game.TurnPlayerRadioOn" 1', "!wait 2", f'cgf "Game.SetPlayerRadioFrequency" {frequency}', "!wait 6")
    on, tuned, signal = radio(game)
    heard = on and signal != 0 and abs(signal - frequency) <= 0.01        # what IsPlayerListening does
    print(f"    {name}: radio on {on:d}, tuned to {tuned:g}, signal {signal:g}, listening {heard:d}")
    return heard


def kept(game, name):
    return f"{name} is kept from the Pip-Boy" in (game.log("EngineFixes") or "")


@check("pipboy-music-off", fault=None, controls=False)
def off(game, kit):
    switch(game, "off")
    safe(game)
    broadcast(game)
    deaf = [s[0] for s in STATIONS if not tune(game, s)]
    if any(kept(game, s[0]) for s in STATIONS):
        raise Wrong("With bPipboyMusic=0 the log still says that a station is kept from the Pip-Boy.")
    if not tune(game, STATIONS[0]):
        raise CantTell("Diamond City Radio couldn't be tuned again before the save")
    file = game.saves() / f"{SAVE}.fos"
    game.run(f"save {SAVE}", "!wait 5")
    for _ in range(20):
        if file.exists() and file.stat().st_mtime >= game.began:
            break
        time.sleep(1)
    else:
        raise CantTell(f"the save didn't get to {file}")
    time.sleep(3)
    CARRY.mkdir(parents=True, exist_ok=True)
    for f in game.saves().glob(f"{SAVE}.*"):
        shutil.copy2(f, CARRY / f.name)
    if deaf:        # after the save, which the second run needs either way
        raise CantTell(f"with the fix off the player didn't hear: {', '.join(deaf)}. It did hear the others, and the save is made.")
    return "With the fix off the player listens to all four stations (by what IsPlayerListening reads). Saved while tuned to 98."


@check("pipboy-music-on", fault=None, controls=False)
def on(game, kit):
    switch(game, "on")
    safe(game)
    broadcast(game)
    heard = [s[0] for s in STATIONS if tune(game, s)]
    if heard:
        raise Wrong(f"With the fix on the player still listens to: {', '.join(heard)}.")
    if missing := [s[0] for s in STATIONS if not kept(game, s[0])]:
        raise Wrong(f"The log doesn't say that these are kept from the Pip-Boy: {', '.join(missing)}.")
    if not tune(game, SHROUD):
        raise Wrong("The player can't listen to Silver Shroud Radio either, which the fix shouldn't touch.")
    return "With the fix on the player is listening to none of the four, but to Silver Shroud Radio, and the log names all four as kept."


@check("pipboy-music-world", fault=None, controls=False)
def world(game, kit):
    switch(game, "on")
    safe(game)
    broadcast(game)
    reached = lambda name: f"{name} reaches a radio in the world" in (game.log("EngineFixes") or "")
    where = {}
    for name, frequency, plugin, number, base_radio in STATIONS:
        transmitter = game.form(plugin, number)
        base = game.form(*base_radio)
        game.run(f"{transmitter}.enable", "!wait 1", f"player.placeatme {base} 1", "!wait 8")
        where[name] = "where the player was"
        if not reached(name):
            game.run(f"player.moveto {transmitter}", "!wait 2")
            settle(game)
            game.run(f"player.placeatme {base} 1", "!wait 10")
            where[name] = "next to its transmitter"
        print(f"    {name}: radio {base} {where[name]}, reached {reached(name)}")
    if missing := [s[0] for s in STATIONS if not reached(s[0])]:
        raise Wrong(f"No radio in the world was given these stations: {', '.join(missing)}.")
    return ("A placed radio was given each of the four stations, by the log. Whether sound comes out was not measured. "
            + "; ".join(f"{n}: {w}" for n, w in where.items()) + ".")


@check("pipboy-music-receiver", fault=None, controls=False)
def received(game, kit):
    """A placed radio's own receiver gets the station's signal, while the player's, tuned the same, gets none."""
    switch(game, "on")
    safe(game)
    broadcast(game)
    lines, wrong = [], []
    for name, frequency, plugin, number, base in STATIONS:
        transmitter = game.form(plugin, number)
        game.run(f"{transmitter}.enable", f"player.moveto {transmitter}", "!wait 2")
        settle(game)
        before = receivers(game)
        game.run(f"player.placeatme {game.form(*base)} 1", "!wait 8")
        game.run('cgf "Game.TurnPlayerRadioOn" 1', "!wait 2", f'cgf "Game.SetPlayerRadioFrequency" {frequency}', "!wait 8")
        new = {h: v for h, v in receivers(game).items() if h not in before}
        on, tuned, signal = radio(game)
        said = ", ".join(f"{h:08X} on {o:d} tuned {t:g} signal {g:g}" for h, (o, t, g) in new.items()) or "none"
        line = f"{name}: new receivers: {said}; the player's: on {on:d} tuned {tuned:g} signal {signal:g}"
        print(f"    {line}")
        lines.append(line)
        if not new:
            raise CantTell(f"{name}: the placed radio made no receiver")
        if not any(o and abs(g - frequency) <= 0.01 for o, _, g in new.values()) or not on or signal != 0:
            wrong.append(line)
    if wrong:
        raise Wrong(". ".join(wrong))
    return ". ".join(lines) + "."


@check("pipboy-music-save", fault=None, controls=False)
def saved(game, kit):
    switch(game, "on")
    carried = list(CARRY.glob(f"{SAVE}.*"))
    if not any(f.suffix == ".fos" for f in carried):
        raise CantTell(f"there is no save from the first run in {CARRY}")
    # The game only loads a save it knows of, so this game writes one under the name first, and the carried one
    # takes its place.
    file = game.saves() / f"{SAVE}.fos"
    game.run(f"save {SAVE}", "!wait 5")
    for _ in range(20):
        if file.exists() and file.stat().st_mtime >= game.began:
            break
        time.sleep(1)
    else:
        raise CantTell(f"the save didn't get to {file}")
    time.sleep(3)
    for f in carried:
        shutil.copy2(f, game.saves() / f.name)
    x = game.state()["place"][0]
    game.run(f"player.setpos x {x + 300}", "!wait 0.5")
    moved = game.state()["place"][0]
    if abs(moved - x) < 100:
        raise CantTell("the player didn't move, so a load couldn't be told from no load")
    said = lambda: (game.log("EngineFixes") or "").count("the saved game was tuned to")
    old = said()
    game.run(f"load {SAVE}")
    s = settle(game, 15)
    if abs(s["place"][0] - moved) < 100:
        raise CantTell("the player is where they were before the load, so the save didn't load")
    on_, tuned, _ = radio(game)
    if on_ or tuned != 0:
        raise Wrong(f"After loading a save tuned to 98 the radio on is {on_:d} and the frequency {tuned:g}.")
    if said() <= old:
        raise Wrong("The radio is off, but the log doesn't say that the saved game was tuned to a station.")
    line = re.findall(r"the saved game was tuned to [^\r\n]*", game.log("EngineFixes"))[-1]
    return f"The save tuned to 98 loaded with the radio off and frequency 0. Log: {line}"
