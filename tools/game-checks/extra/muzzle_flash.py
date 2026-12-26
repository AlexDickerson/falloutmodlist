"""The muzzle flash follows the muzzle device and the barrel. The plugin logs what it gives the flash of a gun at its first shot.

python check.py --file extra/muzzle_flash.py ...
python extra/muzzle_flash.py --as "<thread title>" --slots "<game-slots folder>" --out pictures\\name     six pictures per device, at night"""
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from checks import RIFLE_AMMO, Wrong, check, replaced       # noqa: E402
from parts_and_reloads import fit, in_hand, only_one                 # noqa: E402
from session import CantTell                                # noqa: E402

GUN = "MW1Mike4.esp", "000001"      # M4A1 from Modern Warfare, whose muzzles cover every device
MUZZLES = {"Bare": "000031", "FlashHider": "0000A8", "Compensator": "0000AD", "Brake": "0000AB", "Suppressor": "0000AA"}
STANDARD_BARREL, SHORT_BARREL = "00000A", "000072"
SAID = re.compile(r"00000014 with gun (\w+): (.+?), barrel ([\d.]+) of the usual length, flash (.*) at size ([\d.]+), light ([\d.]+)")


def first_shot(game, *parts):
    """What the plugin gave the flash of this gun: device, barrel, model, size and light."""
    gun = game.form(*GUN)
    only_one(game, gun)
    for part in parts:
        fit(game, gun, game.form(GUN[0], part))
    game.hold(gun, game.form(*RIFLE_AMMO), 90)
    before = len(SAID.findall(game.log("MuzzleFlash") or ""))
    # Once in a while the game ignores the first press after a gun is drawn.
    if not any(game.shots(0.1) >= 1 for _ in range(3)):
        raise CantTell(f"the gun doesn't fire with {', '.join(parts)}")
    lines = SAID.findall(game.log("MuzzleFlash") or "")[before:]
    if not lines:
        raise Wrong(f"The plugin said nothing about the first shot with {', '.join(parts)}.")
    _, device, barrel, model, size, light = lines[-1]
    return device, float(barrel), model, float(size), float(light)


@check("flash-devices", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, MUZZLES["Bare"] if number in MUZZLES.values() else number)))
def devices(game, kit):
    found = {name: first_shot(game, STANDARD_BARREL, part) for name, part in MUZZLES.items()}
    told = "; ".join(f"{name}: size {f[3]:g}, light {f[4]:g}, {f[2]}" for name, f in found.items())
    if wrong := [f"{name} counts as {f[0]}" for name, f in found.items() if f[0] != name]:
        raise Wrong(f"{', '.join(wrong)}. {told}")
    if not found["FlashHider"][3] < found["Compensator"][3] <= found["Bare"][3]:
        raise Wrong(f"The sizes are in the wrong order. {told}")
    return told


@check("flash-barrel", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, STANDARD_BARREL if number == SHORT_BARREL else number)))
def barrel(game, kit):
    usual, short = (first_shot(game, part, MUZZLES["Bare"]) for part in (STANDARD_BARREL, SHORT_BARREL))
    told = f"Standard barrel {usual[1]:g}: size {usual[3]:g}, light {usual[4]:g}. 11.5 inch barrel {short[1]:g}: size {short[3]:g}, light {short[4]:g}."
    if not (short[1] < usual[1] and short[3] > usual[3] and short[4] > usual[4]):
        raise Wrong(f"The short barrel has no larger flash. {told}")
    return told


def swap(game, part):
    """Fits a part while the gun stays in hand, and tells the plugin's line for the shot after it."""
    gun = game.form(*GUN)
    game.run(f'player.cf "ObjectReference.AttachModToInventoryItem" {gun} {part}', "!wait 1.5")
    if part not in in_hand(game, gun)["parts"]:
        raise CantTell(f"{part} didn't go on while the gun was in hand")
    game.settle()
    if game.shots(0.1) < 1:
        raise CantTell("the gun doesn't fire after the swap")
    return SAID.findall(game.log("MuzzleFlash") or "")[-1]


@check("flash-swap", fault=replaced("form", lambda form: lambda plugin, number: form(plugin, MUZZLES["Bare"] if number == MUZZLES["Suppressor"] else number)))
def swapped(game, kit):
    before = first_shot(game, STANDARD_BARREL, MUZZLES["Bare"])
    after = swap(game, game.form(GUN[0], MUZZLES["Suppressor"]))[1]
    if (before[0], after) != ("Bare", "Suppressor"):
        raise Wrong(f"The flash went from {before[0]} to {after} when a suppressor was fitted with the gun in hand.")
    return "The flash follows a suppressor fitted with the gun in hand."


def pictures():
    """Like pictures.py, but in the dark and in front of a wall, where the light shows."""
    import pictures as p

    class Night(p.Studio):
        def light(self):
            self.game.ready()
            self.game.run(f"fw {self.weather}", "set gamehour to 0", "!wait 1.5")
    p.Studio = Night
    p.SEVERAL["fire"] = 6
    entries = [{"item": "flash", "subject": name, "gun": list(GUN), "parts": [[GUN[0], STANDARD_BARREL], [GUN[0], part]], "poses": ["fire"]}
               for name, part in MUZZLES.items()]
    entries.append({"item": "flash", "subject": "Short barrel", "gun": list(GUN), "parts": [[GUN[0], SHORT_BARREL], [GUN[0], MUZZLES["Bare"]]], "poses": ["fire"]})
    folder = Path(sys.argv[sys.argv.index("--out") + 1])
    series = folder.with_name(folder.name + "-series.json")
    import json
    series.write_text(json.dumps(entries), encoding="utf-8")
    return p.main([*sys.argv[1:], "--series", str(series)])


if __name__ == "__main__":
    sys.exit(pictures())
