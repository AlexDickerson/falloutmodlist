"""A gun that the game or a plugin refuses changes no weapon slot (Field Inventory 0.21.11, Rig 0.3.4).

python check.py --file extra/slot_refusals.py --list <new plugins> ...

Not with --no-ui. The Pip-Boy only takes real keys, so the game's window comes to the front for them. What the slots hold is read
from the save. Set RIG_PICTURES and run rig-aid of extra/rig.py to see whether the panel shows Rig's reason."""
import contextlib
import re
import struct
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import G3, M4, MP5, Wrong, check        # noqa: E402
from session import CantTell        # noqa: E402

PISTOL = "combinedarmsnv.esp", "00A94A"      # the M9: a 10mm can get an automatic receiver, and then it is a primary
PRIMARIES = M4, MP5, G3
KEY_I, KEY_E, KEY_DOWN, KEY_TAB = 0x17, 0x12, 0x150, 0x0F       # scan codes; I opens the Pip-Boy on its inventory
fault = {"on": False}


@contextlib.contextmanager
def broken(game, kit):
    fault["on"] = True
    try:
        yield
    finally:
        fault["on"] = False


def slots(game):
    """The weapon in each slot, from a save made now: primary, primary, sidearm, melee, thrown."""
    import saved_choices as saved
    raw = saved.write(game, "SlotCheck").with_suffix(".f4se").read_bytes()
    _, _, data = saved.words(raw, "IMFI", "SLOT")
    values, out = struct.unpack(f"<{len(data) // 4}I", data), []
    at = 0
    if not fits(values):
        raise CantTell(f"the slot record isn't laid out as expected: {values}")
    while at < len(values):
        out.append((f"{values[at]:08X}", values[at + 2:at + 2 + values[at + 1]]))
        at += 2 + values[at + 1]
    return out


def fits(values):
    at = count = 0
    while at + 1 < len(values):
        at += 2 + values[at + 1]
        count += 1
    return at == len(values) and count == 5


def lines(game, since=0):
    return (game.log("FieldInventory") or "")[since:].splitlines()


def bare(game, *guns):
    """Only these guns, none in hand and none in a slot."""
    game.run("player.unequipall", "player.removeallitems", "!wait 1")
    game.reload()
    if any(form != "00000000" for form, _ in slots(game)):
        raise CantTell("the slots weren't empty at the start")
    game.run(*(f"player.additem {game.form(*g)} 1" for g in guns), "!wait 1")


@contextlib.contextmanager
def nobody(game):
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    try:
        yield
    finally:
        game.run(*(f"{p}.enable" for p in people), "!wait 1")


@contextlib.contextmanager
def pipboy(game):
    """The game's own Pip-Boy, which starts on the first weapon."""
    import rig
    rig.real_key(game, KEY_I)
    time.sleep(3)
    if "PipboyMenu" not in game.state()["menus"]:
        raise CantTell(f"I didn't open the Pip-Boy: {game.state()['menus']}")
    try:
        yield lambda scan: rig.real_key(game, scan)
    finally:
        rig.real_key(game, KEY_TAB)
        time.sleep(3)


@check("slots-from-pipboy", fault=broken)
def from_pipboy(game, kit):
    """Three primaries and a pistol, equipped one right after the other: two primaries and the pistol get a slot, the third is refused."""
    with nobody(game):
        bare(game, *(PRIMARIES[:2] if fault["on"] else PRIMARIES), PISTOL)
        since = len(game.log("FieldInventory") or "")
        with pipboy(game) as key:
            for _ in range(4):
                key(KEY_E)
                key(KEY_DOWN)
        told = [line for line in lines(game, since) if "equip" in line]
        refused = [m for line in told for m in re.findall(r"equip ([0-9A-F]{8}) refused: Both primary", line)]
        now = slots(game)
        game.reload()
        later = slots(game)
    primaries = {game.form(*g) for g in PRIMARIES}
    held = {form for form, _ in now[:2]}
    if len(set(refused)) != 1 or not held <= primaries or len(held) != 2 or refused[0] in held or now[2][0] != game.form(*PISTOL):
        raise Wrong(f"Three primaries and a pistol from the Pip-Boy: refused {refused}, slots {now}. Log: {' | '.join(told)}")
    if later != now:
        raise Wrong(f"After a load the slots went from {now} to {later}.")
    return f"From the Pip-Boy two primaries and the pistol got a slot, and {refused[0]} was refused. A load keeps the slots."


@check("slots-refused-in-power-armor", fault=broken)
def in_power_armor(game, kit):
    """Both primary slots full, the sidearm's free. In power armor all four guns are refused, and the slots stay as they are."""
    import power_armor_guns as pa
    import rig
    with nobody(game):
        bare(game, M4, MP5)
        for gun in M4, MP5:
            game.run(f"player.equipitem {game.form(*gun)}", "!wait 2")
            game.reload()       # what is in hand gets a free slot
        game.run("player.unequipall", *(f"player.additem {game.form(*g)} 1" for g in (G3, PISTOL)), "!wait 1")
        before = slots(game)
        if {f for f, _ in before[:2]} != {game.form(*M4), game.form(*MP5)} or before[2][0] != "00000000":
            raise CantTell(f"the slots weren't filled as planned: {before}")
        with pa.in_suit(game) if not fault["on"] else contextlib.nullcontext():
            game.ready()
            since = len(game.log("FieldInventory") or "")
            for row in range(4):
                with rig.panel(game):
                    rig.keys(game, *[rig.UP] * 9, *[rig.DOWN] * row, rig.E)
                    game.run("!wait 1")
            told = [line for line in lines(game, since) if re.search(r"equip", line)]
            after = slots(game)
            game.reload()
            later = slots(game)
    tried = {m for line in told for m in re.findall(r"equip ([0-9A-F]{8}), stack", line)}
    if not fault["on"] and not {game.form(*G3), game.form(*PISTOL)} <= tried:
        raise CantTell(f"the keys didn't reach the G3 and the pistol. Log: {' | '.join(told)}")
    if after != before or later != before:
        raise Wrong(f"Refused in power armor, the slots went from {before} to {after}, and after a load {later}. Log: {' | '.join(told)}")
    return f"In power armor {len(tried)} guns were tried from the panel, and the slots stayed {before}, also after a load."


@check("pipboy-in-combat", fault=None)
def in_combat(game, kit):
    """ALE-285: an MP5 without a slot, asked for in the Pip-Boy during a fight, has to stay out of the player's hands."""
    import rig
    bare(game, MP5)
    since = len(game.log("FieldInventory") or "")
    with rig.fight(game):
        with pipboy(game) as key:
            key(KEY_E)
            time.sleep(1)
        game.run("!wait 2")
        held = game.number(f"player.getequipped {game.form(*MP5)}")
    told = " | ".join(line for line in lines(game, since) if re.search(r"equip|slot|combat|Pip-Boy", line))
    if "refused" not in told and not held:
        raise CantTell(f"the key didn't reach the gun. Log: {told}")
    if held:
        raise Wrong(f"The MP5 without a slot is in hand during the fight. Log: {told}")
    return f"The Pip-Boy refused the MP5 without a slot during a fight. Log: {told}"
