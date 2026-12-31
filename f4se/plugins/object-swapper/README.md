# Object Swapper

Swaps placed objects for others while the game loads them, as `Data\*_SWAP.ini` files say. No plugin has to edit the cells.

Made from [Base Object Swapper](https://github.com/powerof3/BaseObjectSwapperF4) by **powerofthree** ([Nexus](https://www.nexusmods.com/fallout4/mods/67528)), version 2.2.0. The idea, the file format, the hook and the order of the rules are powerofthree's work. License and credit: [THIRD-PARTY-NOTICES.md](../../THIRD-PARTY-NOTICES.md).

It reads the same files, so mods made for the original need no change. It stays off if the original's DLL is loaded too.

```ini
[Forms]
; what|by what|changes|chance. An ID with its plugin, or an editor ID
0x1234~Fallout4.esm|0x5678~Fallout4.esm
0x1234~Fallout4.esm|0x800~A.esp,0x801~A.esp|posR(0,0,5/10),rotR(0,0,90),scale(1.0/1.5)|chance(50)

[Forms|DiamondCityLocation,-SomeCell]
; only there: a location, region, cell or keyword. With - not there

[References]
; one placed object instead of all of a kind

[Transforms]
; what|changes|chance, without a swap
```

- `pos` and `rot` replace the place and the angle in degrees, `posR` and `rotR` add to them. `scale` multiplies, `scaleA` sets percent. `a/b` picks a value between the two.
- `flags(0x...)` and `flagsC(0x...)` set and clear record flags.
- `chance` gives the same result for an object every time, `chanceL` the same for all of a kind in a location, `chanceR` a new one at each load.
- If several lines fit, the last counts. A line with conditions goes before one without.

`ObjectSwapper.log` counts the working lines of each file, names every line that doesn't work and why, and lists the first 200 swaps.

## Files that come with it

`IronMan_Beds_SWAP.ini` makes 11 kinds of decorative beds usable, except at Libertalia. Based on [No More Useless Beds - ESPless](https://www.nexusmods.com/fallout4/mods/86751) by **bp42s**. Beds in precombined meshes stay as they are.

## Editor IDs

The game drops the editor IDs of most objects, so a line that names an object by its editor ID fails (29 of 29 lines in one log of the original) unless another mod keeps them (the original lists Baka Framework as a requirement; Hydra probably did it too). IDs with a plugin always work.

## What differs from the original

- Written against this repository's library, for 1.10.163 only, without the original's five extra libraries.
- Swaps arrows, grenades and hazards like 1.1.0 did; 2.2.0 no longer hooks grenades.
- A line that isn't understood is logged and left out. The original can crash on some of them, such as one without a `|`.
- `chance` rolls other numbers, so another half of the objects is swapped at `chance(50)`.

## Limits

Objects in precombined meshes keep their old look, because the game draws the combined mesh.

Of the 212 decorative beds placed in Fallout4.esm, 190 are in precombined meshes. Only 9 that are neither precombined nor disabled lie outside Libertalia. Whether a precombined one becomes usable wasn't tested.

## Tested in the game

0.1.0 in a server copy, December 31, 2026: a swap of a kind, of one object, `scale(2.0)` and a condition (`-` with a location) work. A mattress and a sleeping bag open the sleep menu, four beds at Libertalia stay as they were.

- One start crashed while loading (d3d11.dll, with pme.dll in the stack); cause unknown, and this DLL wasn't in the stack. Ten more starts with the plugin and ten without had no crash.
- Not tested: projectiles and hazards, leveled lists as targets, `chanceL` and `chanceR`, flags, moving and turning.

The hooks are slots 0x16 and 0xAA of `TESObjectREFR`, `Hazard`, `ArrowProjectile` and `GrenadeProjectile`, as in the original.
