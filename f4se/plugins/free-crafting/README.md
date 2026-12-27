# Free Crafting

Weapon mods and armor mods, power armor included, need no perks and no materials. Guns and armor stay uncraftable.

The plugin edits the recipes in memory after the game's data has loaded, so it needs no masters and covers mods added
later. An ESP would need more than 254 masters for the current list.

`Data/F4SE/Plugins/FreeCrafting.ini` has a switch for each kind of recipe. Only `bWeaponMods` and `bArmorMods` are on.
The others are `bRobotMods`, `bChems`, `bFood`, `bAmmo`, `bExplosives`, `bMaterials` and `bSettlement`.

What stays:

- A loose weapon or armor part in the ingredients, such as the one a heavy suit limb takes. Its perk requirements go.
- Power armor repair, scrap yields, and recipes that our patches switched off.
- Conditions other than "has this perk", such as quest unlocks.

`FreeCrafting.log` counts what was changed.
