"""The player's shots are made from one recording. The plugin logs each shot it makes, and how long the sound was that the game played.

python check.py --file extra/gun_sounds.py ...

Run it in one copy: copies that share the mod folder overwrite each other's shots. It doesn't judge how the shots sound."""
import re

from checks import RIFLE_AMMO, Wrong, check, replaced
from parts_and_reloads import fit, only_one
from session import CantTell

GUN = "MW1Mike4.esp", "000001"      # M4A1 from Modern Warfare, whose muzzles cover every device
MUZZLES = {"bare": "000031", "compensator": "0000AD", "brake": "0000AB", "suppressor": "0000AA"}
STANDARD_BARREL, SHORT_BARREL = "00000A", "000072"
MADE = re.compile(r"made \S*?(shot\d+)\.wav: (\S+), barrel ([\d.]+) of the usual, (\w+), (\w+), in (\d+) ms")
PLAYED = re.compile(r"played \S*?(shot\d+)\.wav, length (\d+)")


def shoot(game, *parts):
    """Fires twice, because the plugin asks for the length of a sound at the shot after it."""
    gun = game.form(*GUN)
    only_one(game, gun)
    for part in parts:
        fit(game, gun, game.form(GUN[0], part))
    game.hold(gun, game.form(*RIFLE_AMMO), 90)
    for _ in range(2):
        if game.shots(0.05) < 1:
            raise CantTell("the gun doesn't fire")


def made(game):
    log = game.log("GunSounds")
    if log is None:
        raise Wrong("Gun Sounds has no log.")
    return MADE.findall(log)


@check("sound-devices", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, MUZZLES["bare"] if number in MUZZLES.values() else number)))
def devices(game, kit):
    for part in MUZZLES.values():
        shoot(game, STANDARD_BARREL, part)
    shots = made(game)
    if missing := set(MUZZLES) - {s[3] for s in shots}:
        raise Wrong(f"No shot was made for: {', '.join(sorted(missing))}.")
    return f"{len(shots)} shots made, the slowest in {max(int(s[5]) for s in shots)} ms."


@check("sound-barrel", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, STANDARD_BARREL if number == SHORT_BARREL else number)))
def barrel(game, kit):
    shoot(game, STANDARD_BARREL, MUZZLES["bare"])
    shoot(game, SHORT_BARREL, MUZZLES["bare"])
    lengths = sorted({float(s[2]) for s in made(game) if s[3] == "bare"})
    if len(lengths) < 2:
        raise Wrong(f"The short and the standard barrel share one shot: {lengths}.")
    return f"The barrels count as {lengths[0]:g} and {lengths[-1]:g} of the usual length."


@check("sound-played", fault=replaced("log", lambda log: lambda plugin: re.sub(r"length \d+", "length 10", log(plugin) or "")))
def played(game, kit):
    """The files are silent for 10 ms until the plugin fills them, after the game started."""
    shoot(game, STANDARD_BARREL, MUZZLES["bare"])
    found = PLAYED.findall(game.log("GunSounds") or "")
    if not found:
        raise CantTell("the plugin logged no length")
    told = ", ".join(f"{name} {length}" for name, length in found)
    if short := [name for name, length in found if int(length) < 500]:
        raise Wrong(f"The game played silence for {', '.join(short)}. Lengths: {told}")
    return f"The game played the filled files. Lengths: {told}"
