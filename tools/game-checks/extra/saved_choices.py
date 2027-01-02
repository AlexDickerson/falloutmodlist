"""What Rig, Ammo Switch and Select Fire keep in a save, read from the save's .f4se file (Rig 0.3.0, Ammo Switch 0.1.4).

Two runs. The first has the older plugins and leaves a save. The second has the new ones and loads it:

python check.py --file extra/saved_choices.py --only util-load,saved-choices-write --list {} ...
python check.py --file extra/saved_choices.py --only util-load,plugins,saved-choices-load,rig-in-power-armor --list <new plugins> --prove ...

The save goes through a folder in the temp directory, or through SAVED_CHOICES. Not with --no-ui: the first run uses the rig screen.
rig-in-power-armor fails with Rig 0.2.0, which forgets the rig when a save made in power armor loads."""
import contextlib
import os
import re
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from checks import M4, Wrong, check, in_mode, m4        # noqa: E402
from session import CantTell        # noqa: E402

SAVE = "SavedChoices"
CARRY = Path(os.environ.get("SAVED_CHOICES") or Path(tempfile.gettempdir()) / "saved_choices")
AP_AMMO = "AmmoSwitch.esp", "000802"
fault = {"on": False}


@contextlib.contextmanager
def altered(game, kit):
    """The save is changed before it loads, so what comes out must not be taken for right."""
    fault["on"] = True
    try:
        yield
    finally:
        fault["on"] = False


# ---------------------------------------------------------------- the .f4se file
def code(text):
    return int.from_bytes(text.encode(), "big")


def records(raw):
    """{(plugin, type): (version, where its data starts, length)}. A merged DLL names the feature before its records (f4se/shared/SaveSections.h)."""
    if len(raw) < 20 or raw[:4] not in (b"F4SE", b"ES4F"):
        raise CantTell("the .f4se file doesn't start as expected")
    at, found = 20, {}
    for _ in range(struct.unpack_from("<I", raw, 16)[0]):
        plugin, chunks, length = struct.unpack_from("<3I", raw, at)
        at += 12
        end = at + length
        for _ in range(chunks):
            kind, version, size = struct.unpack_from("<3I", raw, at)
            if kind == code("FEAT"):
                plugin, = struct.unpack_from("<I", raw, at + 12)
            else:
                found[plugin, kind] = version, at + 12, size
            at += 12 + size
        if at != end:
            raise CantTell("the .f4se file wasn't read correctly")
    if at != len(raw):
        raise CantTell(f"{len(raw) - at} bytes of the .f4se file are left over")
    return found


def words(raw, plugin, kind):
    version, at, size = records(raw).get((code(plugin), code(kind)), (0, 0, 0))
    if not version:
        raise CantTell(f"the save has no record of {plugin}")
    return version, at, raw[at:at + size]


def rig_record(raw):
    version, _, data = words(raw, "IMRG", "RIGS")
    if version not in (2, 3, 4):
        raise CantTell(f"the rig record has version {version}")
    values = iter(struct.unpack(f"<{len(data) // 4}I", data))
    take = lambda: next(values)
    many = lambda: [take() for _ in range(take())]
    out = {"version": version, "given": take(), "setups": {}, "built in": {}, "loads": {}}
    for _ in range(take()):
        form = take()
        setup = out["setups"][f"{form:08X}"] = {"stimpaks": take(), "grenades": take(), "magazines": many()}
        if version >= 4:        # the ammo of each magazine pouch, 0 for the gun's own
            out["loads"][f"{form:08X}"] = [f"{take():08X}" for _ in setup["magazines"]]
        setup["aid"] = [f"{i:08X}" for i in many()]
        if version >= 3:
            out["built in"][f"{form:08X}"] = take(), take()
    out["fight"] = take(), [(take(), take(), take()) for _ in range(take())], take()
    out["returns"], out["worn"] = (take(), f"{take():08X}") if version >= 3 else (0, None)
    if list(values):
        raise CantTell("the rig record is longer than expected")
    return out


def pairs(raw, plugin, kind, form):
    _, _, data = words(raw, plugin, kind)
    count = struct.unpack_from("<I", data)[0]
    if len(data) != 4 + count * struct.calcsize(form):
        raise CantTell(f"the record of {plugin} has an unexpected length")
    return {f"{k:08X}": v for k, v in struct.iter_unpack(form, data[4:])}


def kept(file):
    raw = file.with_suffix(".f4se").read_bytes()
    return {"rig": rig_record(raw), "ammo": pairs(raw, "IMAS", "CHCE", "<II"), "mode": pairs(raw, "IMSF", "MODE", "<IB")}


def write(game, name):
    """Saves, and returns the file."""
    file = game.saves() / f"{name}.fos"
    old = file.stat().st_mtime_ns if file.exists() else 0
    game.run(f"save {name}", "!wait 5")
    for _ in range(20):
        if file.exists() and file.stat().st_mtime_ns != old and file.with_suffix(".f4se").exists():
            time.sleep(2)
            return file
        time.sleep(1)
    raise CantTell(f"the save didn't get to {file}")


def lines(game, plugin):
    return (game.log(plugin) or "").splitlines()


# ---------------------------------------------------------------- the checks
@check("saved-choices-write", controls=False)
def make(game, kit):
    """A rig with an added pouch and changed ones, armor-piercing ammo and semi-auto on the M4A1."""
    import rig
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    rig.outfit(game, (rig.STIMPAK, 5), (rig.MED_X, 2), (rig.POUCH, 1), (AP_AMMO, 200))
    game.run("!press 72", "!wait 1.5")
    if not game.state()["paused"]:
        raise CantTell("H didn't open the rig screen")
    rig.keys(game, *[rig.LEFT] * 9, *[rig.RIGHT] * 3, rig.DOWN, rig.E, rig.RIGHT, rig.DOWN, rig.E, *[rig.RIGHT] * 4, rig.E, rig.ESCAPE)     # as in rig-screen
    game.run("!wait 1")
    m4(game)
    game.settle()
    game.run("!press 66", "!wait 5")
    in_mode(game, "semi")
    game.ready()
    file = write(game, SAVE)
    now, gun = kept(file), game.form(*M4)
    setup = now["rig"]["setups"].get(game.form(*rig.SCAVENGER))
    if now["rig"]["version"] > 3:
        raise CantTell(f"this copy has the new Rig already: its record is version {now['rig']['version']}")
    if not setup or setup["magazines"] != [2, 1, 2, 3, 1] or setup["aid"] != [game.form(*rig.MED_X)] or now["ammo"].get(gun) != int(game.form(*AP_AMMO), 16) or gun not in now["mode"]:
        raise CantTell(f"the choices weren't all made, the save has {now}")
    CARRY.mkdir(parents=True, exist_ok=True)
    for end in (".fos", ".f4se"):
        shutil.copyfile(file.with_suffix(end), CARRY / f"{SAVE}{end}")
    return f"Saved in {CARRY}: {now}"


@check("saved-choices-load", fault=altered)
def load(game, kit):
    import rig
    source = CARRY / f"{SAVE}.fos"
    if not source.exists():
        raise CantTell(f"there is no save from the first run in {CARRY}")
    game.ready()
    file = write(game, SAVE)        # the game only loads a save it knows of
    for end in (".fos", ".f4se"):
        shutil.copyfile(source.with_suffix(end), file.with_suffix(end))
    if fault["on"]:
        raw = bytearray(file.with_suffix(".f4se").read_bytes())
        _, at, _ = words(bytes(raw), "IMRG", "RIGS")
        struct.pack_into("<I", raw, at + 6 * 4, 3)      # the first magazine pouch: given, count, form, two counts, the length, then this
        _, at, _ = words(bytes(raw), "IMSF", "MODE")
        raw[at + 8] ^= 1
        file.with_suffix(".f4se").write_bytes(raw)
    before = {p: len(lines(game, p)) for p in ("Rig", "AmmoSwitch", "SelectFire")}
    game.load(SAVE, game.slots.sleep)
    wanted, wrong = kept(source), []
    pouches = game.number(f"player.getitemcount {game.form(*rig.POUCH)}")
    if pouches:
        wrong.append(f"{pouches:g} pouches came back into the inventory")
    told = [line for p, n in before.items() for line in lines(game, p)[n:]]
    if not any("loaded 1 rig setups" in line for line in told):
        wrong.append("Rig.log doesn't say 'loaded 1 rig setups'")
    wrong += [line for line in told if re.search(r"error|discarded|could not", line, re.I)]
    for turn in ("the older save", "its own save"):
        name = f"{SAVE}Again"
        now = kept(write(game, name))
        for what, a, b in (("the rigs", wanted["rig"]["setups"], now["rig"]["setups"]), ("the first rig", wanted["rig"]["given"], now["rig"]["given"]),
                           ("the ammo", wanted["ammo"], now["ammo"]), ("the fire modes", wanted["mode"], now["mode"])):
            if a != b:
                wrong.append(f"after loading {turn}, {what} went from {a} to {b}")
        r = now["rig"]
        if r["version"] < 3 or any(int(a, 16) for loads in r["loads"].values() for a in loads) or r["returns"] or r["worn"] != game.form(*rig.SCAVENGER) or list(r["built in"].values()) != [(4, 1)]:
            wrong.append(f"after loading {turn}, the new record has {r}")
        if turn == "the older save":
            game.load(name, game.slots.sleep)
    if wrong:
        raise Wrong("; ".join(wrong) + ".")
    return f"The older save and one more save and load kept everything: {now}"


@check("rig-in-power-armor", fault=altered)
def armored(game, kit):
    """A save made in power armor, then a fight. The Scavenger's rig holds two grenades and two Stimpaks, pockets hold one grenade."""
    import power_armor_guns
    import rig
    people = [a["id"] for a in game.actors()]
    game.run(*(f"{p}.disable" for p in people), "!wait 2")
    try:
        rig.outfit(game, (rig.STIMPAK, 5), (rig.FRAG, 3))
        with power_armor_guns.in_suit(game):
            game.ready()
            file = write(game, f"{SAVE}Suit")
            raw = bytearray(file.with_suffix(".f4se").read_bytes())
            if fault["on"]:
                _, at, data = words(bytes(raw), "IMRG", "RIGS")
                struct.pack_into("<I", raw, at + len(data) - 4, 0)      # the worn rig
                file.with_suffix(".f4se").write_bytes(raw)
            worn = rig_record(bytes(raw))["worn"]
            game.load(f"{SAVE}Suit", game.slots.sleep)
            if not power_armor_guns.wears_suit(game):
                raise CantTell("the player isn't in the suit after the load")
            since = rig.length(game)
            with rig.fight(game):
                started = rig.said(game, r"fight started, within reach (.*)", since)
    finally:
        game.run(*(f"{p}.enable" for p in people), "!wait 1")
    if not started or not started[-1].startswith("2 grenades") or f"{game.form(*rig.STIMPAK)}: 2 of 5" not in started[-1]:
        raise Wrong(f"After loading a save made in power armor, a fight starts with {started or 'nothing'} within reach. The save names the rig {worn}.")
    return f"After loading a save made in power armor, a fight starts with {started[-1]} within reach."
