# New guns (IronManNewGuns.esp)

Brings new gun mods to the list's rules. The Five-seveN and the AN-94 are in `GUNS` of `build.py`; the others are in `guns.py`.

| Gun | Source (Nexus) | Round | Fire | Magazines |
| --- | --- | --- | --- | --- |
| FN Five-seveN | 77872 | 5.7mm | semi | 20, 30 |
| SIG Sauer P220 | 97289 | .45 | semi | 8 |
| SIG Sauer P226 | 97289 | 9mm | semi | 17, 21 |
| SIG Sauer P322 | 97289 | .22 | semi | 20 |
| SIG Sauer P365 XMacro | 97289 | 9mm | semi | 17 |
| Heckler & Koch HK45C | 104895 | .45 | semi | 8, 10 |
| Izhmash AN-94 | 51615 | 5.45mm | semi, 2-round burst, full auto | 30, 45, 60 |
| Heckler & Koch HK433 | 95527 | 5.56 | semi, full auto | the mod's |
| IWI Galil ACE 32 | 95527 ("CR-56 AMAX") | 7.62x39 | semi, full auto | the mod's |
| KBP OTs-14 Groza | 68252 | 9x39 | semi, full auto | 20 |
| Benelli M2 | 55488 | 12 gauge | semi | 6, 8 |
| KS-23 (and the unique Molniyeotvod) | 71131 | 4 gauge | pump | tube |
| Accuracy International L115A3 | 108689 ("L118A2") | .338 Lapua | bolt | 5, 10 |
| PGW C14 Timberwolf | 108689 | .338 Lapua | bolt | 5, 10 |
| CheyTac M200 | 95527 ("HDR") | .408 CheyTac | bolt | the mod's |
| AMSD OM 50 Nemesis | 76201 ("Katt-AMR") | .50 BMG | bolt | 5, 7 |

Also the 15 Russian grenades and mines of 83803.

```
python -I build.py --mods <folder with the unpacked gun mods> --live <live-plugin snapshot> --data <Fallout 4 Data> --out <folder>
```

The mods' own files are not changed, and no mod file or plugin goes in this repository. Each gun's Tactical Reload patch is read for its gun record and then left out.

## What it does
- Damage comes from the ammo. Value is 100, as the FN P90. Pistols weigh what the real ones do; the other guns keep their authors' weight and speed (the AN-94 has the AK-74M's).
- One receiver per gun, with all its fire modes. It has no recipe and no loose item. The sight slot (the Groza's pistol grip slot) moves from the receiver to the gun: the game opens the weapon bench only for a gun with a recipe at one of its own slots.
- Camos, color copies, reticles, blueprints, kits, damage and perk parts, caliber and ammo parts, grip tapes, grips that are only numbers and extra laser settings have no recipe, no loose item and are in no build. Their records stay.
- The Groza's grenade launcher is retired with them: it needs its own round, a switcher item and scripts that show debug messages. The gun's script and the mod's quest are off.
- Made-up and Call of Duty brand names of sights, lasers and muzzle parts are replaced by plain ones.
- No recipe makes a gun, ammo, grenade or mine. The other parts' recipes are the authors'; Free Crafting makes them cost nothing.
- Iron sights have no zoom.
- The guns are ordinary ones: no full-screen item view when one is picked up (the HK45C, L115A3 and C14 had it), and they can be scrapped.
- No loot: the Five-seveN's and KS-23's injection quests do not start, and the AN-94's trunks are empty containers without a model.
- The 10mm suppressor is the list's again, the objects the AN-94 moved in the USS Constitution are back, and the moddable weapons list holds both the HK45C and the sniper rifles.

## What stays placed in the world
- HK45C: one pickup in the Commonwealth.
- KS-23: the Molniyeotvod and three other objects in the Relay Tower's reactor level.
- L115A3 and C14: the mod's "Bounty Hunt" quest, with a note in Diamond City and two snipers.
- AN-94: nothing (its trunks are emptied). Five-seveN, SIGs: nothing.

## Load order
- `trim_archives.py` repacks two general archives before install: the L118A2 pack's without its 6 copies of vanilla behaviour files (they would replace Tactical Reload's, See-Through-Scopes' and others'), and the M2's without its own `dank_gunllinject.pex`:

```
python -I trim_archives.py --mods <folder with the unpacked gun mods> --out <folder>
```

- The new gun mods load before `prp.esp` (in the test list: right after `SigSauerP320.esp`). Several override cells; PRP and the list's plugins have to win them.
- `IronManNewGuns.esp` loads after `prp.esp`. Leave the Tactical Reload patches out.
- Masters that the list does not load yet are the new gun mods themselves and the grenade pack. It also needs `Munitions - Advanced Calibers.esp` (in the list) for .338 and .408.
- The SIG pistols' pose fix (file 371044) is installed over them, without its "3rd person anims quick fix" folder.

## Still needed, in other plugins' lists
None of these were changed.

| What | Where | Which guns |
| --- | --- | --- |
| Gun family: pistol | bullet-time `IronMan_GunFamilies.txt` | Five-seveN, P220, P226, P322, P365, HK45C |
| Gun family: assault | same | AN-94, HK433, Galil ACE, Groza |
| Gun family: shotgun | same | M2, KS-23 |
| Gun family: sniper | same | L115A3, C14, M200, OM 50 |
| Sidearm list (the keyword is in the patch) | field-inventory `FieldInventory_Sidearms.txt` | the six pistols |
| Codex entry | field-inventory `codexdata.js` | all 16 |
| Automatic guns and fire rates | item-card-info | AN-94, HK433, Galil ACE, Groza |
| Mod credits | item-card-info `IronMan_ModCredits.txt` | all |
| Muzzle parts | muzzle-flash `IronMan_GunParts.txt` | every muzzle and barrel suppressor |
| Faster burst (the real gun's is about 1800 rounds a minute) | select-fire `SelectFire_BurstRates.txt` | AN-94 |
| Slide lock | slide-lock `IronMan_SlideLock.txt` | the six pistols |
| Lights and lasers | gun-lights | every rail part with a light or laser |
| Also to check | | magazines, gun sounds and echo, sizes, sight positions, AmmoSwitch, ammo modifiers |

## Suggested enemy loadout entries
Not applied: `enemy-loadouts/loadouts.json` is another thread's. Forms are `plugin|object ID`; each new plugin also goes in its `masters` and each name in `names`.

| Pool | Guns |
| --- | --- |
| Guns: pistols, common | `SigSauerP322.esp\|014A09` |
| Guns: pistols, uncommon | `SigSauerP220.esp\|0179A8`, `SigSauerP226.esp\|015298`, `SigSauerP365.esp\|015202`, `FN57.esp\|000F9B` |
| Guns: pistols, rare | `HK45.esp\|00001E` |
| Guns: assault rifles, uncommon | `[COD]BO6Gilroy.esp\|000F99` |
| Guns: assault rifles, rare | `[COD]BO6Kent.esp\|000F99`, `MWAN94.esp\|006304`, `Groza.esp\|000FF1` |
| Guns: shotguns, uncommon | `M2Agency.esp\|000800` |
| Guns: shotguns, rare | `PigAAMKS23.esp\|01277C` |
| Guns: rifles, rare | `L118A2.esp\|000002`, `L118A2.esp\|00206C`, `[COD]BO6Hugo.esp\|006304`, `Winters_Katt-AMR.esp\|000001` |

The grenades and mines are better left out of loot until someone has weighed their blasts against the base game's.
