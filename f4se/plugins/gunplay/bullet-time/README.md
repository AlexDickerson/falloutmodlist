# Bullet Time

Hold a key while aiming to slow time. How much depends on the type of gun, so weaker or shorter-ranged guns can get more out of it.

| Family | World speed |
| --- | --- |
| Pistols and shotguns | 30% |
| Bolt and lever actions, single shots | 40% |
| Full-power rifles that reload themselves | 65% |
| 5.56 rifles, AKs and other light rifles | 80% |
| SMGs, machine guns and everything else | No slowdown |

These are first drafts. You slow down as much as the world does, so you gain aiming time and not a higher rate of fire. It costs action points while it lasts, and stops when they run out or when you lower the gun. In hold mode, letting go stops it. In toggle mode, press again to stop. Loading a save or switching modes clears the toggle. It doesn't start during V.A.T.S., Jet or bleeding out.

## Settings

The Bullet Time page in MCM sets the keys (G or the lower mouse side button), hold or toggle, and for each family the world's speed, your own speed and the cost. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\BulletTime.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\BulletTime\settings.ini`. `iKey` and `iMouseButton` are positions in the dropdowns: add a key to both `config.json` and `KEYS` in `main.cpp`.

`Data\F4SE\Plugins\IronMan_GunFamilies.txt` says which gun is in which family. It ships as its own mod folder, `GunFamilies`, because other plugins read it too: use [GunFamilies.h](../../../shared/GunFamilies.h). [tools/gun-families](../../../../tools/gun-families) makes it from the live plugins. A gun that isn't in it counts as `other`.

## How it works

The game already has a slow time with one speed for the world and one for the player, `VATS::SetMagicTimeSlowdown`, which its slow time effects (Jet) use. The plugin sets it from the player's update, once per frame. There are no scripts and no ESP.

Checked in a disassembly of 1.10.163:

- V.A.T.S. runs the same clock. If it takes over, the plugin clears its own values and leaves the clock alone.
- The game writes the slowdown into saves. The plugin ends it before each save, so no save gets stuck in slow motion, also after removing the plugin.
- Action points are charged the way holding breath with a scope charges them.

`BulletTime.log` in the F4SE log folder lists how many guns were sorted, and each start and end with the gun, its family and the action points.

Needs Address Library for F4SE Plugins. Keyboard and mouse only.
