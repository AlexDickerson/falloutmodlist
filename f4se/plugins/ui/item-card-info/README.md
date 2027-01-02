# Item Card Info

Adds rows to the item card, so the effects of our other plugins are visible in the game. It also calls armor a damage threshold instead of a resistance, to match the rule in Damage Threshold. Item names, UI files and plugin records are not changed.

| Item | Row | Comes from |
| --- | --- | --- |
| Restricted weapon | `Requires: Power armor` | The weapon list in `PowerArmorWeapons.esp`. Hidden while its player switch is off |
| Gun | `Strength: 4` | [Weapon Strength](../../gunplay/weapon-strength), with the player's perks. Goes by the gun's own round, not the one loaded |
| Gun | `Noise: 75` | [Gun Noise](../../gunplay/gun-noise): 200 without a suppressor, 75 with one, 10 with one and a subsonic round. Goes by the gun's own round, not the one loaded |
| Armor | `Endurance: 7`, or `Endurance (full set): 7` on a piece that covers only part of the body | [Derived Stats](../../gameplay/derived-stats). Goes by the armor rating. Clothes, helmets and power armor have none |
| Ammo | `Damage: 50` | The ammo record. Hidden if it is 0 |
| Anything from a mod | `By Niero` | `IronMan_ModCredits.txt`, see [Mod authors](#mod-authors). Can be turned off in MCM |
| Ammo in a tier | `Enemy armor: -25` | The tier in `AmmoModifiers.esp`. The round ignores 25 armor. Hidden if 0 |

The rows show in the Pip-Boy, containers, vendor menus, workbenches and cooking stations. They follow edits to those ESPs, so there is nothing to keep in step here. Each part is optional: without a plugin's ESP or DLL, its rows are left out.

- The Pip-Boy keeps a card until the item changes or the game reloads. A value changed with the console, or the MCM switch, can take until then to show.
- `Enemy armor` also shows while `bApplyRule` is 0 in Damage Threshold, when it has no effect.
- A gun's card shows nothing about the ammo it is loaded with.

## Threshold wording

| Where | Before | Now |
| --- | --- | --- |
| Armor on the item card, energy, fire and cold included | `DMG Resist` | `DMG Threshold` |
| Electric armor on the item card | Added to energy | `Electric Threshold`, in a row of its own |
| Electric damage of a weapon | Added to energy | Still added, with a row `Electric part` that says how much |
| Radiation and poison on the item card | Grouped under `DMG Resist` | `Rad Resist` and `Poison Resist`, each in a row of its own |
| Armor and weapon mods, legendary effects, perks, chems | `Damage and Energy Resistance` | `Damage and Energy Threshold` |
| Effect and stat names | `Damage Resistance`, `Energy Resist` | `Damage Threshold`, `Energy Threshold` |

Radiation and poison don't follow the threshold rule, so they stay a resistance. A text that mixes them is split, such as `Damage Threshold and Poison Resistance`. The label is short because FallUI shrinks a longer one to fit.

- Fire and cold have an icon each on the card. Electric has none, so it gets a row with text.
- `Electric part` is the weapon's own value, before perks. The energy number stays the sum, because FallUI's lists use it.
- The Pip-Boy's bottom bar and body view still add electric armor to energy.
- Texts are changed as the game reads them, so mods added later are covered too. Quest, dialogue and terminal texts are left alone.
- Without `DamageThreshold` everything still says resistance. The wording does change while `bApplyRule` is 0.
- `src/Wording.h` holds the rules, and `tests/TextTests.cpp` runs them on texts from the game and the list.

## Mod authors

The last row names the author of the mod an item comes from, as given on its Nexus page. Base game items have none.

- `IronMan_ModCredits.txt` holds the plugin, mod name, author and a short author text. [tools/mod-credits](../../../../tools/mod-credits) makes it. Run that after adding a gear mod, or the mod's items show no author.
- The mod that first added an item counts, not the ones that change it. Our own outfits credit the armor mods they are made of.
- The card shows about 28 letters, so long lists end in "and others". The table keeps the full list.
- The name is in the row's label, because FallUI's field for the value has room for about five letters.
- At a workbench each attachment names its author in its description, and the card of the item itself says `Gun by`, `Weapon by` or `Armor by`. Rows that take an attachment off name nobody, and neither do the receivers our own plugin adds.
- Our shared attachments credit the mod their model comes from. The table has a line for each of them, so rebuild it with those plugins.
- Other plugins can read the table with [ModCredits.h](../../../shared/ModCredits.h).

## Rows in other menus

A plugin with a menu of its own can ask for the same rows with [ItemCardRowsAPI.h](include/ItemCardRowsAPI.h), so new ones show there without a change. It gives all rows but the mod author, whose full text is in [ModCredits.h](../../../shared/ModCredits.h). The game's own numbers, such as damage and thresholds, are not included. Its energy numbers contain the electric part.

## Fire rate and DPS

The game's own fire rate is wrong for many automatic guns, 2700 for an AK-74. The plugin corrects it on cards and in item lists. FallUI works out DPS from it, so that follows.

- For an automatic gun, the game divides 20 shots by the length of the firing animation. It looks the length up for each combination of parts. When it finds none, it keeps the length meant for semi-auto, and the rate comes out 3.3 times too high.
- The plugin takes the gun's speed times the shots per second of its animation instead. `IronMan_FireRates.txt` has that number for every gun whose animation could be found, made by `tools/fire-rates`. The others count as 9.09, which is what the Creation Kit gives nearly every automatic gun. Hit logs matched that for the Flamer. The ACR and the HK UMP fire 18% slower than it, because of their own animations.
- A gun that can have an automatic or burst receiver shows its automatic rate with every receiver and fire mode, because receivers only enable fire modes. DPS in semi-auto therefore reads as in full auto. `IronMan_AutomaticGuns.txt` lists those guns. It comes from the receivers in the attachment plugin, so renew it when they change.
- Other semi-auto guns, bolt action and single-shot guns keep the game's number, which comes from the gun's record.
- Only the number shown changes, not how fast a gun fires.
- The fire rate is corrected where the menus ask for it, as a ratio. The function that answers is left alone, because "Fire Rate Shows RPM" replaces it to show rounds per minute, and its menus work out DPS to match. Both work together, in any load order.

## How it works

The game fills every item card in two functions: `PipboyInventoryData::PopulateItemCardInfo` for the Pip-Boy and `InventoryUserUIUtils::PopulateItemCardInfo_Helper` for the other menus. The DLL redirects all five calls to them and adds its rows after the game's own, using the game's functions for that. The menu draws any row it is given, in the vanilla interface and in FallUI.

Rows are used instead of a description because FallUI draws only one description per card, and legendary items need it.

The armor label comes from the interface's table of labels, which is changed once after the plugins load. Descriptions all pass through `TESDescription::GetDescription`, where they are reworded on the way out.

Needs Address Library for F4SE Plugins. The log is `ItemCardInfo.log` in the F4SE log folder. Its line at startup says how many weapons and ammo types were found, and how many labels and names were reworded, and for how many plugins the author is known.
