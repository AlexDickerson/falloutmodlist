# Blocked Shot Icon

Shows a shield next to the enemy health bar after you hit something, like Fallout: New Vegas.

| Icon | Meaning |
| --- | --- |
| Shield | Armor stopped the shot. By default that means only the minimum damage got through |
| Split shield | The target had armor there, but your ammo's piercing removed all of it |
| None | The shot got through normally, or there was no armor |

The icon appears after a hit, not while aiming, because armor protects only the body part that was hit. It stays for 3 seconds, or until your next hit changes it, and shows only while the bar is on the enemy you hit. All pellets of a shotgun blast that land together count as one shot.

Burning and other lasting effects don't change the icon.

## Settings

`Data\F4SE\Plugins\BlockedShotIcon.ini` sets the cutoff for "blocked", the time, and the icon's position and size. It is read when the game starts and each time a save loads, so you can tune it without restarting.

## How it works

[Damage Threshold](../../gunplay/damage-threshold) reports each hit after armor. The DLL adds the icon to the enemy health bar of the loaded HUD while the game runs, and draws it itself. It replaces no interface file, so it works with the base game's HUD and is meant to work with FallUI - HUD.

The game copies only the areas of certain clips on the bar to the screen and cuts off everything outside them. The area of `MeterBar_mc` is worked out from what it contains, so the icon sits inside that clip.

It finds the bar through the game's own `HUDEnemyHealthMeter` object, and the enemy the bar shows through the interface data the game keeps for it. Both were read from a disassembly of 1.10.163.

## If something is missing

Without Damage Threshold, or with a version older than this plugin, there is no icon and the game runs as before. The same is true while `bApplyRule` is 0. `BlockedShotIcon.log` in the F4SE log folder says whether it connected, whether the icon could be added, and the numbers behind each icon shown.

Needs Address Library for F4SE Plugins.
