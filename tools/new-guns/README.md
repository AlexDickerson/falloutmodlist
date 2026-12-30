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
- The HK45C's, L115A3's and C14's lasers and lights are casings in the mods, lit by a second part. The game doesn't fit a part's includes when the part is attached, so `casings.py` builds a copy of each casing's model that holds the light or laser itself, under `meshes/IronManNewGuns` beside the plugin (those models are the authors' work and are not committed). The casing also takes that part's changes to the gun, and the On and Off parts have no recipe: L and U switch them.
- Each gun hands a character its own round: the authors' lists named another one or none.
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

## Lists and loot
The guns' entries in the other plugins' tables (gun families, sidearms, loose guns, automatic guns, fire and burst rates, mod credits) and in `enemy-loadouts/loadouts.json` are in the repository. The same table's rare ammo holds .338 and 4 gauge. Stores are unchanged. The grenades and mines are not in loot.
