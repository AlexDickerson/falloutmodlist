# Gun Noise

How far enemies hear your shots depends on the suppressor and on the round in the gun.

| Gun | Noise | Noticed indoors through a wall | Indoors in the open | Outdoors in the open |
| --- | --- | --- | --- | --- |
| No suppressor, any round | 200 | 29 m | 40 m | 50 m |
| Suppressed | 75 | 11 m | 28 m | 35 m |
| Suppressed, subsonic round | 10 | never | never | never |

The distances are calculated from the game's formula, not measured. A loud gun of the base game has noise 100. Only the player's shots change.

- **Every gun counts the same.** Mod authors set noise levels without a pattern, so the gun's own level is ignored. That includes energy weapons and launchers.
- **Suppressed** means the gun has the keyword `HasSilencer` or `s_20_Silenced`, which suppressors add. Some suppressors in the list have the keyword but forgot to lower the noise; they work here.
- **Silent guns without a suppressor**, such as the Syringer, keep the game's noise. So do thrown weapons.
- The bullet makes its own noise, which stays as it is: enemies notice one that passes within about 5 m, or that hits something in view within about 22 m.

## Subsonic rounds

`GunNoise.esp` has one form list, `IronMan_SubsonicAmmo` (`800`): .45, .38, .32, .455, 9x39mm and .300 Blackout. Add an ammo record in xEdit to make it subsonic. Don't rename the file or renumber the list, because the DLL looks it up. The round in the gun counts, also after a switch with [ammo-switch](../ammo-switch).

## Settings

The Gun Noise page in MCM sets the three numbers. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\GunNoise.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\GunNoise\settings.ini`.

## Showing the noise

[Item Card Info](../../ui/item-card-info) shows the number on a gun's card, and so does the inventory panel. Another plugin can ask for it with [GunNoiseAPI.h](include/GunNoiseAPI.h). It goes by the gun's own round, not the one loaded.

## How it works

Checked in a disassembly of 1.10.163. `TESObjectWEAP::Fire` ends by storing a noise number on the shooter for 2 seconds. The plugin replaces the player's number there. An enemy then notices the shot if

`noise * ((range - distance) / range)² * (1, or 0.4 without line of sight) > 20`

- The range is 4096 units (58 m) indoors and 5120 (73 m) outdoors. Nothing is heard beyond it.
- Walls only count as line of sight or not, so one wall muffles as much as ten. Height counts a quarter, so the floor above hears well.
- Walking and a sharp-eyed enemy add a little. That part is left out of the table.

`GunNoise.log` in the F4SE log folder has a line whenever the gun, round or noise differs from the shot before.

Needs Address Library for F4SE Plugins, Munitions and its Advanced Calibers add-on.
