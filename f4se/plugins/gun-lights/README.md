# Gun Lights

The flashlight on the gun in hand works, and its laser can be switched off.

- **L** switches the flashlight, **U** the laser. Each key only does something if the gun has that part and is drawn; otherwise a short message says so.
- Hold **U** to step through the laser's colors: original, red, green, blue, purple, infrared. Each laser attachment remembers its own, on every gun and in every save (`Data\F4SE\Plugins\GunLights_Colors.txt`). NPCs keep the mod's color.
- An infrared laser only shows while night vision is on, through goggles, a helmet or a scope. It stays hidden in thermal vision. The tap still switches it.
- The light goes out while the gun is put away and comes back when it is drawn, also on the next gun that has one.
- Every gun gets the same brightness, range and width, set on the Gun Lights page in MCM together with the keys. The mods themselves range from 1.25 to 4 in brightness and from 720 to 4200 in range.
- After the game starts, the light is off and the laser on. Loading a save doesn't change either.
- Only the player uses the switches. NPCs aim their lasers along the gun and keep their own colors.

Changes in MCM apply when the pause menu closes. They are kept in `Data\MCM\Settings\GunLights.ini`, which also works without MCM.

## How it works

Checked in a disassembly of 1.10.163:

- Flashlight parts already have a real spotlight: a `BSValueNode` at the lens holds the number of an add-on node record, which names a light with the "off by default" flag. The game switches those on for NPCs only. The plugin calls the same function (ID 1427484) on the player's gun, which also shows the glow in the lens.
- In first person the game keeps the gun around point (0, 0, 0) of the map, not around the player, so a light on it would shine from there. The plugin makes that light on a node of its own and moves it along with the gun every frame.
- The numbers in the light records are changed only while the game makes the light, so NPCs and helmet lamps keep theirs.
- A laser is a shape on the gun. The plugin hides the shapes named in [Rules.h](src/Rules.h), and shows only what it hid itself.
- The mods draw the laser's dot as a flat disc of one color. In first person the plugin gives it a small bright middle in a faint glow: it changes the texture, its size, the color and the blending on the dot's shape, on a copy of its material. The texture is ours, drawn by [laser_dot.py](../../../tools/gun-lights/laser_dot.py). Dots with a moving texture keep the mod's texture and size.
- Without Auto Beam, Gun Lights checks the projectile path each frame. A raised first-person gun converges on a point traced through the centre of the world camera, falling back to the first-person eye and player angles if the projection is unavailable. The beam blends from the eye target to the barrel between 5 and 15 degrees off axis. Reloads fade convergence out and back over 0.15 seconds. NPC and third-person beams follow their own emitters. On a miss the raised first-person laser keeps a visible spot against the sky. Other beams use the far end of the ray. The beam keeps its model length. The dot and beam are positioned in their respective parent frames, accounting for offsets in the mesh.
- With Auto Beam installed it still places the laser. Gun Lights logs this and only applies its existing alignment correction after that placement.
- Night vision is an image space modifier. The game keeps the active ones in a list (`TES`, offset 0xA0), and the plugin looks for names with "NightVision", "NVG", "_NV" or "ScopeTargetingIR" in it, without "Thermal". Four thermal sights have a filter with "NightVision" in its name and are left out one by one. A new mod whose filter has another name needs an entry in [Rules.h](src/Rules.h).
- Night vision multiplies all light, which blew the dot up into a white square. While it is on, every laser's dot is dimmer and doesn't grow on the screen up close (numbers in [Rules.h](src/Rules.h), matched to West Tek's goggles).
- The game can rebuild a gun at any time, so both are checked four times a second.

`GunLights.log` says how many lights it found and when each was switched.

Other plugins can read the switches, see `include/GunLightsAPI.h`. The radial menu in Field Inventory does.

## Laser diagnostics

Set `bLaserTiming=1` under `[Debug]` in `Data\MCM\Settings\GunLights.ini` to log average and worst microseconds per active call over ten seconds, ray and skip counts, loading boundaries and sampled convergence. The camera line compares the old player ray with the world ray in degrees and game units and includes horizontal direction components for turning checks. Off by default. The measurements include physics waits but exclude time waiting for the plugin mutex.

Loading clears the player and NPC pairs. Placement resumes on a player update after the screen closes. No tracing while paused or when both shapes are hidden. Nearby NPCs share a one-second refresh cycle, up to four actors per frame. Beyond 4000 units from the camera they are skipped. Their rays stop at 8000 units.

## Limits

- Placement needs a recognizable beam and dot pair. A model with only one of them keeps its own placement.
- A flashlight model without a `BSValueNode` counts as having no light.
- The laser's bonus to accuracy stays while the beam is off.

Needs Address Library for F4SE Plugins. No ESP and no scripts.
