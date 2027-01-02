# Muzzle Flash

The flash of a shot depends on what is on the muzzle and on how long the barrel is. It covers everyone's guns, so a raider with a flash hider is harder to spot too.

| On the muzzle | Size | Light | Shape |
| --- | --- | --- | --- |
| Nothing | 100% | 100% | As the gun's mod made it |
| Flash hider | 45% | 35% | The same |
| Compensator | 90% | 90% | Narrow, tilted up by 35 degrees |
| Muzzle brake | 120% | 110% | The same |
| Suppressor | 12% | 5% | The same |

A barrel half as long as usual for its round makes the flash and its light about 1.6 times as large, one twice as long about 0.6 times. That is also the limit. Behind a suppressor the barrel doesn't matter. These numbers are first drafts.

Energy guns, launchers and guns that aren't in the list keep their flash. So do suppressors whose mod brings its own small flash.

## Settings

The Muzzle Flash page in MCM has size and light for each device, how much the barrel counts, and switches for the shapes and for other people's guns. Changes apply to the next shot after the pause menu closes. MCM keeps them in `Data\MCM\Settings\MuzzleFlash.ini`, which also works without MCM.

## The list of parts

`Data\F4SE\Plugins\IronMan_GunParts.txt` says which muzzle part is which device and how long each barrel is. It ships as its own mod folder, `GunParts`, because other plugins read it too: use [GunParts.h](../../../shared/GunParts.h). [tools/gun-parts](../../../../tools/gun-parts) makes it.

## How it works

Checked in a disassembly of 1.10.163:

- The game makes one `MuzzleFlash` per gun in hand at the first shot, with the flash model and a light from the projectile, and keeps it until the gun is put away. The plugin looks up the gun's parts at every shot, because a muzzle device can be swapped while the gun is in hand, and sets the color and reach of the light on the first shot of each new flash and whenever its look changes. The constructor hook clears the previous mark even if the game reuses a memory block.
- Each frame the game copies the muzzle's place, directions and size to the flash. The plugin hands it a changed copy, so the gun itself isn't touched. Different factors for the three directions make the shapes, without new models.
- Sparks and smoke that a flash model borrows from the game's shared particles may not follow the size.
- The projectile stays the same, so this doesn't clash with ammo switching.

`MuzzleFlash.log` in the F4SE log folder has a line for each gun that fires for the first time since it was drawn: device, barrel, flash model, size and light.

Needs Address Library for F4SE Plugins. No ESP and no scripts.
