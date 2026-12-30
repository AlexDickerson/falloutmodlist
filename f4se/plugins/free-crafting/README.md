# Free Crafting

Crafting needs no perks and no materials: weapon, armor and robot mods, chems, food, ammo, explosives and settlement
building. Only grenade and mine weapon types count as explosives. Separate patches disable gun and armor recipes.
Free Crafting leaves their costs alone. Alex may bring costs back later in another form, such as a currency.

The plugin edits the recipes in memory after the game's data has loaded, so it needs no masters and covers mods added
later. An ESP would need more than 254 masters for the current list.

`Data/F4SE/Plugins/FreeCrafting.ini` has a switch for each kind of recipe, all on: `bWeaponMods`, `bArmorMods`,
`bRobotMods`, `bChems`, `bFood`, `bAmmo`, `bExplosives`, `bMaterials` and `bSettlement`.

What stays:

- A loose weapon or armor part in the ingredients, such as the one a heavy suit limb takes. Its perk requirements go.
- Power armor repair, scrap yields, and recipes that our patches switched off.
- Separate quest and global unlocks, negative perk checks and other conditions. For a two-condition
  `GetGlobalValue == 1 OR HasPerk == 1` on the crafting subject, the free perk satisfies the whole pair.
  Removing just the perk would make the global mandatory. Other OR groups stay intact.

`FreeCrafting.log` counts what was changed.
