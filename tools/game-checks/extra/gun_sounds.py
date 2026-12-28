"""The player's shots are made from one recording. The plugin logs each shot it makes, and what the game did with it when it was fired.

python check.py --file extra/gun_sounds.py ...

Run it in one copy: copies that share the mod folder overwrite each other's shots. sound-played needs a sound output
that is on in Windows. Nothing here judges how the shots sound."""
import re
import sys
from pathlib import Path

from checks import CHECKS, RIFLE_AMMO, Wrong, check, replaced
from session import CantTell

sys.path.insert(0, str(Path(__file__).resolve().parent))
before = len(CHECKS)
from parts_and_reloads import fit, only_one     # noqa: E402

del CHECKS[before:]     # that file's own checks aren't wanted here

GUN = "DakM43.esp", "000004"       # Bullpup Scout Rifle, 5.56, whose muzzles cover every device
# The brake's gun didn't fire in two runs of another rifle, as the third gun tried. Last, to tell the brake from the position.
MUZZLES = {"bare": "00004F", "compensator": "00004C", "suppressor": "00004E", "brake": "00004D"}
STANDARD_BARREL, SHORT_BARREL = "000043", "000042"      # 65.8 and 56.5 cm
MADE = re.compile(r"made \S*?(shot\d+)\.wav: (\S+), barrel ([\d.]+) of the usual, (\w+), (\w+), in (\d+) ms")
FIRED = re.compile(r"fired \S*?(shot\d+)\.wav, (.+)")


def shoot(game, *parts):
    """Fires a new gun with these parts. A press now and then does nothing, so it gets three."""
    gun = game.form(*GUN)
    only_one(game, gun)
    for part in parts:
        fit(game, gun, game.form(GUN[0], part))
    game.hold(gun, game.form(*RIFLE_AMMO), 90)
    for _ in range(3):
        if game.shots(0.1) >= 1:
            return
        game.settle()
    raise CantTell(f"the gun didn't fire in three presses, state {game.state()['gun_state']}")


def made(game):
    log = game.log("GunSounds")
    if log is None:
        raise Wrong("Gun Sounds has no log.")
    return MADE.findall(log)


@check("sound-devices", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, MUZZLES["bare"] if number in MUZZLES.values() else number)))
def devices(game, kit):
    stuck = []
    for name, part in MUZZLES.items():      # every one is tried, so one run shows which of them don't fire
        try:
            shoot(game, STANDARD_BARREL, part)
        except CantTell as error:
            stuck.append(f"{name}: {error}")
    if stuck:
        raise CantTell("; ".join(stuck))
    shots = made(game)
    fired = {name for name, _ in FIRED.findall(game.log("GunSounds"))}
    if missing := set(MUZZLES) - {s[3] for s in shots if s[0] in fired}:
        raise Wrong(f"No own shot was fired with: {', '.join(sorted(missing))}.")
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
    found = dict(FIRED.findall(game.log("GunSounds") or ""))
    told = "; ".join(f"{name}: {what}" for name, what in found.items())
    lengths = {name: int(m[1]) for name, what in found.items() if (m := re.search(r"is playing, length (\d+)", what))}
    if not lengths:
        raise CantTell(f"the game played none of the shots, is a sound output on in Windows? {told or 'None was fired.'}")
    if short := [name for name, length in lengths.items() if length < 500]:
        raise Wrong(f"The game played silence for {', '.join(short)}. {told}")
    return f"The game played the filled files. {told}"
