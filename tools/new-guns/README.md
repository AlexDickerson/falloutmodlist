# New guns (IronManNewGuns.esp)

Brings new gun mods to the list's rules, one entry per gun in `GUNS` of `build.py`. So far:

| Gun | Source | Round | Fire | Magazines |
| --- | --- | --- | --- | --- |
| FN Five-seveN | Nexus 77872, with its Tactical Reload patch | 5.7mm | semi | 20, 30 |
| Izhmash AN-94 | Nexus 51615, "MW AN94" 2K | 5.45mm | semi, 2-round burst, full auto | 30, 45, 60 |

```
python -I build.py --fn <folder with FN57.esp> --fn-tr <folder with FN57_TR.esp> --an <folder with MWAN94.esp> --live <live-plugin snapshot> --data <Fallout 4 Data> --out <folder>
```

The mods' own files are not changed, and no mod file or plugin goes in this repository.

## What it does
- Damage comes from the ammo. Weight, value and speed follow the closest guns on the list: value 100 as the FN P90, the AN-94's weight 5.0 and speed 1.25 as the AK-74M. The Five-seveN's weight, 1.7, is the real pistol loaded, in pounds.
- One receiver per gun, with all its fire modes. It has no recipe and no loose item, so the bench has nothing to choose. The sight slot moves from the receiver to the gun: the game opens the weapon bench only for a gun with a recipe at one of its own slots, and a gun whose only own slot is the receiver's would be left out.
- Camos, blueprints, color copies, grip tapes, laser settings, perk, prestige and damage parts and the other receivers have no recipe, no loose item and are in no build. Their records stay.
- No recipe makes a gun or its ammo. The other parts' recipes are the authors'; Free Crafting makes them cost nothing.
- Iron sights have no zoom.
- No loot: the Five-seveN's injection quest does not start, and the AN-94's trunks are empty containers without a model.
- The 10mm suppressor is the list's again, and the objects the AN-94 moved in the USS Constitution are back.

## Load order
- `MWAN94.esp` must load before `prp.esp`. It overrides four interiors and one exterior cell, and PRP has to win them, or their precombined meshes break.
- `IronManNewGuns.esp` loads after `prp.esp`. Leave `FN57_TR.esp` out; its changes are in the patch.

## Still needed, in other plugins' lists
None of these were changed.

| What | Where | Five-seveN | AN-94 |
| --- | --- | --- | --- |
| Gun family | bullet-time `IronMan_GunFamilies.txt` | pistol | assault |
| Sidearm list (the keyword is in the patch) | field-inventory `FieldInventory_Sidearms.txt` | yes | |
| Codex entry | field-inventory `codexdata.js` | yes | yes |
| Automatic guns and fire rates | item-card-info | rate | both |
| Mod credits | item-card-info `IronMan_ModCredits.txt` | yes | yes |
| Muzzle parts | muzzle-flash `IronMan_GunParts.txt` | 4 muzzles | 7 muzzles |
| Faster burst (the real gun's is about 1800 rounds a minute) | select-fire `SelectFire_BurstRates.txt` | | yes |
| Slide lock | slide-lock `IronMan_SlideLock.txt` | yes | |
| Lights and lasers | gun-lights | 4 rail parts | |
| Loot | `enemy-loadouts/loadouts.json` | yes | yes |
| Also to check | Magazines, gun sounds and echo, sizes, sight positions, AmmoSwitch, ammo modifiers | | |
