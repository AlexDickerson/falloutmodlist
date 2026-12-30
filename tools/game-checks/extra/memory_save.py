"""Can a memory be a prepared save? Makes one, then loads it with a changed mod list and goes back to the "main game".

python extra/memory_save.py <folder>      writes three tiny plugins and the lists make.json, moved.json, removed.json there
python check.py --list <folder>/make.json --no-ui --file extra/memory_save.py --only memory-save-make ...
python check.py --list <folder>/moved.json --no-ui --file extra/memory_save.py --only memory-save-load ...    (or removed, combined)

MEMORY_DIR is that folder, MEMORY_SESSION the name of the list (make, moved, removed, combined), MEMORY_STAGE the Min02 stage to save at."""
import hashlib
import json
import os
import shutil
import struct
import sys
import time
from pathlib import Path

PC_ONLY = True      # not for check.py --server: see ../README.md, "Copies on the server"

PATCH = "Unofficial Fallout 4 Patch.esp"
# name: light. Each has one MISC item, 000800.
PLUGINS = {"MemoryRemoved.esp": False, "MemoryMover.esp": False, "MemoryAdded.esp": False, "MemoryAddedLight.esp": True}
# name of the list: (plugins added, those of them that load right after the patch; the others load last)
LISTS = {"make": (["MemoryRemoved.esp", "MemoryMover.esp"], ["MemoryRemoved.esp", "MemoryMover.esp"]),
         "moved": (list(PLUGINS), ["MemoryRemoved.esp", "MemoryAdded.esp", "MemoryAddedLight.esp"]),
         "removed": (["MemoryMover.esp"], ["MemoryMover.esp"]),
         # added, moved and removed at once, when there is only one session left
         "combined": (["MemoryMover.esp", "MemoryAdded.esp", "MemoryAddedLight.esp"], ["MemoryAdded.esp", "MemoryAddedLight.esp"])}


def sub(sig, data):
    return sig + struct.pack("<H", len(data)) + data


def record(sig, form, data, flags=0):
    return sig + struct.pack("<IIIIHH", len(data), flags, form, 0, 131, 0) + data


def plugin(name, light):
    edid = name.removesuffix(".esp").encode()
    item = record(b"MISC", 0x01000800, sub(b"EDID", edid + b"Token\0") + sub(b"OBND", bytes(12))
                  + sub(b"FULL", edid + b" token\0") + sub(b"DATA", struct.pack("<if", 1, 0.0)))
    group = b"GRUP" + struct.pack("<I4sIII", 24 + len(item), b"MISC", 0, 0, 0) + item
    head = sub(b"HEDR", struct.pack("<fiI", 0.95, 2, 0x801)) + sub(b"MAST", b"Fallout4.esm\0") + sub(b"DATA", bytes(8))
    return record(b"TES4", 0, head, 0x200 if light else 0) + group


def write(folder):
    for name, light in PLUGINS.items():
        mod = folder / "plugins" / name.removesuffix(".esp")
        mod.mkdir(parents=True, exist_ok=True)
        (mod / name).write_bytes(plugin(name, light))
    for label, (added, early) in LISTS.items():
        changes = {"add": [f"plugins/{n.removesuffix('.esp')}" for n in added], "plugins_after": {n: PATCH for n in early}}
        (folder / f"{label}.json").write_text(json.dumps(changes, indent=1), encoding="utf-8")


if __name__ == "__main__":
    write(Path(sys.argv[1]))
    sys.exit()

from checks import M4, RIFLE_AMMO, Wrong, check      # noqa: E402
from session import CantTell                         # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "game-slots"))
from own_list import compose                         # noqa: E402

CAPS, SAVE = ("Fallout4.esm", "00000F"), "MemoryCastle"
QUESTS = {"Min02": "03A457", "DN133": "0AE9A7"}
STAGES_ASKED = 50, 100, 170, 200, 260, 305, 400, 500


def load_order(game):
    """Which plugin has which index in this copy: {"xx" or "FExxx": plugin}. Checked against the game's own answers."""
    spec = json.loads((game.slots.own_folder(game.slots.slot(game.claim, game.copy)) / "spec.json").read_text(encoding="utf-8"))
    layers, text = compose(spec["base"], Path(spec["base"]) / "profiles" / spec["profile"], spec["changes"])
    data = Path(spec["game"]) / "Data"
    files = {f.name.lower(): f for folder in [data, *layers] if folder.is_dir() for f in folder.iterdir() if f.suffix.lower() in (".esp", ".esm", ".esl")}
    names = ["Fallout4.esm", "DLCRobot.esm", "DLCworkshop01.esm", "DLCCoast.esm", "DLCworkshop02.esm", "DLCworkshop03.esm", "DLCNukaWorld.esm"]
    ccc = Path(spec["game"]) / "Fallout4.ccc"
    names += ccc.read_text(encoding="utf-8-sig").split("\n") if ccc.exists() else []
    names += [n[1:] for n in text.splitlines() if n.startswith("*")]
    found, seen = [], set()
    for name in (n.strip() for n in names):
        if name and name.lower() in files and name.lower() not in seen:
            seen.add(name.lower())
            with open(files[name.lower()], "rb") as f:
                flags = struct.unpack_from("<I", f.read(12), 8)[0]
            suffix = Path(name).suffix.lower()
            found.append((name, bool(flags & 1) or suffix in (".esm", ".esl"), bool(flags & 0x200) or suffix == ".esl"))
    order, full, light = {}, 0, 0
    for name, _master, is_light in sorted(found, key=lambda p: not p[1]):
        if is_light:
            order[f"FE{light:03X}"], light = name, light + 1
        else:
            order[f"{full:02X}"], full = name, full + 1
    for plugin_name, number in (M4, ("MemoryMover.esp", "000800")):
        said = game.form(plugin_name, number)
        if named(order, said) != f"{plugin_name.lower()}|{int(number, 16):06X}":
            raise CantTell(f"the load order was worked out wrong: {said} is {named(order, said)}, not {plugin_name} {number}")
    return order


def named(order, form):
    """plugin|number for a form ID of this load order."""
    if not form:
        return form
    key, number = (form[:5], int(form[5:], 16)) if form.upper().startswith("FE") else (form[:2], int(form[2:], 16))
    name = order.get(key.upper())
    return f"{name.lower()}|{number:06X}" if name else f"nothing|{form}"


def look(game, order):
    """What the player has and where, with forms by plugin so that two load orders can be compared."""
    state = game.state()
    gun = state.get("gun") or {}
    seen = {"place": [round(v) for v in state["place"]], "health": state.get("health"), "menus": state["menus"], "paused": state["paused"],
            "gun": {"id": named(order, gun.get("id")), "raw_id": gun.get("id"), "name": gun.get("name"), "loaded": gun.get("loaded"),
                    "ammo": named(order, gun.get("ammo")), "parts": sorted(named(order, p) for p in gun.get("parts", [])),
                    "raw_parts": sorted(gun.get("parts", []))} if gun else None}
    items = {"M4A1": M4, "rifle rounds": RIFLE_AMMO, "caps": CAPS,
             **{f"{n.removesuffix('.esp')} token": (n, "000800") for n in PLUGINS}}
    counts = {}
    for name, (plugin_name, number) in items.items():
        if plugin_name in order.values() or plugin_name.lower() in (n.lower() for n in order.values()):
            counts[name] = game.number(f"player.getitemcount {game.form(plugin_name, number)}")
    seen["counts"] = counts
    for name, number in QUESTS.items():
        quest = game.form("Fallout4.esm", number)
        seen[name] = {"stage": game.number(f"getstage {quest}"),
                      "done": [s for s in STAGES_ASKED if game.number(f"getstagedone {quest} {s}") == 1]}
    try:
        seen["actors"] = game.actors()
    except (CantTell, ValueError) as error:
        seen["actors"] = str(error)
    return seen


def folder():
    return Path(os.environ["MEMORY_DIR"])


def keep(session, notes):
    (folder() / f"{session}-notes.json").write_text(json.dumps(notes, indent=1), encoding="utf-8")


def papyrus(session):
    """The Papyrus log is shared by all copies, so other tests' lines can be in it."""
    log = Path.home() / "Documents" / "My Games" / "Fallout4" / "Logs" / "Script" / "Papyrus.0.log"
    if log.exists():
        shutil.copyfile(log, folder() / f"{session}-papyrus.log")


def wait_loaded(game, done):
    """Loads until done(state). Notes every menu that showed meanwhile and accepts message boxes."""
    menus, boxes, start = set(), 0, time.monotonic()
    while time.monotonic() - start < 120:
        game.slots.sleep(1)
        try:
            state = game.state()
        except (CantTell, ValueError):
            continue
        menus |= set(state["menus"])
        if "MessageBoxMenu" in state["menus"]:
            boxes += 1
            game.run("!press Activate", "!wait 2")
            continue
        if done(state) and "LoadingMenu" not in state["menus"] and not state["paused"]:
            return {"seconds": round(time.monotonic() - start, 1), "menus seen": sorted(menus), "message boxes accepted": boxes}
    raise CantTell(f"not loaded after 120 seconds, menus seen: {sorted(menus)}, last place {game.state()['place']}")


@check("memory-save-make", last=True)
def make(game, kit):
    session, stage = os.environ["MEMORY_SESSION"], int(os.environ["MEMORY_STAGE"])
    order = load_order(game)
    game.run("player.removeallitems", "!wait 1")
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)
    game.run(f"player.additem {game.form(*CAPS)} 123", f"player.additem {game.form('MemoryMover.esp', '000800')} 3",
             f"player.additem {game.form('MemoryRemoved.esp', '000800')} 2", "!wait 1")
    quest = game.form("Fallout4.esm", QUESTS["Min02"])
    game.run("tgm", "coc TheCastleExt", "!wait 20", f"startquest {quest}", "!wait 5")
    for s in (s for s in (100, 170, 200, 260, 305) if s <= stage):
        game.run(f"setstage {quest} {s}", "!wait 15")
    notes = {"order": {k: v for k, v in order.items() if v.startswith("Memory") or v == M4[0]}, "before save": look(game, order)}
    file = game.saves() / f"{SAVE}.fos"
    start = time.monotonic()
    game.run(f"save {SAVE}", "!wait 5")
    notes["save seconds, with 5 s of waiting"] = round(time.monotonic() - start, 1)
    game.run("tgm")
    if not file.exists():
        raise CantTell(f"no save at {file}: {[p.name for p in game.saves().iterdir()]}")
    prepared = folder().parent / "prepared"
    prepared.mkdir(exist_ok=True)
    for f in (file, file.with_suffix(".f4se")):
        if f.exists():
            shutil.copy2(f, prepared)
    notes["files"] = {p.name: p.stat().st_size for p in prepared.iterdir()}
    keep(session, notes)
    papyrus(session)
    return f"Saved {SAVE} at Min02 stage {notes['before save']['Min02']['stage']:g}: {notes['files']}."


@check("memory-save-load", last=True)
def load(game, kit):
    session = os.environ["MEMORY_SESSION"]
    order = load_order(game)
    game.run("player.removeallitems", "!wait 1", f"player.additem {game.form(*CAPS)} 7", "!wait 0.5")
    game.reload()                                   # the "main game"
    main = game.saves() / f"GameCheck{game.slots.slot(game.claim, game.copy)}.fos"
    digest = hashlib.md5(main.read_bytes()).hexdigest()
    notes = {"order": {k: v for k, v in order.items() if v.startswith("Memory") or v == M4[0]}, "main before": look(game, order)}
    keep(session, notes)
    # The game only sees files in its saves folder that were there when it started or that it wrote itself,
    # so it saves under that name first and the prepared files then replace what it wrote
    target = game.saves() / f"{SAVE}.fos"
    game.run(f"save {SAVE}", "!wait 5")
    if not target.exists():
        raise CantTell(f"the game wrote no {target.name} to put the prepared save over")
    for f in (folder().parent / "prepared").iterdir():
        shutil.copyfile(f, game.saves() / f.name)
    home = notes["main before"]["place"]
    game.run("tgm", f"load {SAVE}")
    try:
        notes["load"] = wait_loaded(game, lambda s: abs(s["place"][0] - home[0]) > 1000)
        game.run("!wait 3")
        notes["in the memory"] = look(game, order)
        keep(session, notes)
        papyrus(session)
    finally:
        game.run("tgm")
    start = time.monotonic()
    game.back()
    notes["back to main seconds, with 3 s of waiting"] = round(time.monotonic() - start, 1)
    notes["main after"] = look(game, order)
    notes["main save file unchanged"] = hashlib.md5(main.read_bytes()).hexdigest() == digest
    keep(session, notes)
    compare = ("place", "gun", "counts", "Min02", "DN133")
    different = [k for k in compare if notes["main before"][k] != notes["main after"][k]]
    if different or not notes["main save file unchanged"]:
        raise Wrong(f"The main game isn't as before: {different}, file unchanged: {notes['main save file unchanged']}.")
    return f"Loaded in {notes['load']['seconds']} s, main game as before. See {session}-notes.json."
