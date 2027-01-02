# Enemy loadouts

What enemy groups carry and wear, and how ammo is handed out, as one table (`loadouts.json`, one section per group) and a script that turns it into `IronManLoadouts.esp`.

    python3 build.py <output folder>

- Enemies keep the leveled lists they already point to. The plugin replaces what is inside those lists, so no character records are edited.
- `pick` gives one entry; the number is its weight. `all` gives every entry; the number is the percent chance of each one. `chance_none` is the percent chance that the whole list gives nothing.
- `count` rolls every entry that many times and `counts` sets it per entry. In `all`, `[8, 35]` means 8 rolls with a 35 percent chance. `same` rolls once and repeats that result. `chance_global` lets a perk set the chance.
- `rows` is `all` for a list that names an entry twice: `[entry, rolls, percent]`. `"empty": true` makes a list give nothing.
- `filter` limits items to the builds that carry a keyword, such as sniper rifles. Without it the game picks among all of an item's regular builds, or light, medium and heavy for armor.
- Guns and armor go straight into the lists. Don't link the base game's one-item lists (`LL_Machete`, `LL_Armor_Combat_ArmLeft_Light`): they add a layer and nothing else, unless you need a single build of one gun beside others.
- `legendary` is the global that sets the chance of a legendary item.
- An `id` with a plugin name edits that list. A bare `id` (800 to FFF) is a new list; never reuse or renumber one that has shipped (806 to 809 are retired).
- `pools` are the gun sets, one per type and rarity. A list that picks a pool gets each of its guns written in directly, so a gun added to a pool reaches every enemy and reward that uses it. The builder rounds the odds to fit the 255 entries a list can hold.
- Don't replace a list that names its item (an `ONAM` field, as the `CustomItem_*` quest rewards have): the builder doesn't write that field, so the reward would lose its name.
- `names` maps every other readable name to its form ID. `masters` lists every plugin used, in load order. Take a gun out of its pool and rebuild before removing its mod.
- The `CLL_*` lists in WeaponBalance.esp are no longer used by anything. Edits there have no effect.
- Every entry is level 1. Unleveled World opens level gates anyway, so rarity comes from weights.

Ammo: `IM_Ammo_Common`, `IM_Ammo_Uncommon` and `IM_Ammo_Rare` hold the rounds. `LL_Ammo_Any` mixes the three, and the other random ammo lists link to it or to the three. To make a new round drop, add it to one of the three. Stores name their rounds directly. A single round's list is the base game's `LL_Ammo_*` or `IronMan_Ammo*List` in IronManAmmo.esp: each sets how many rounds one roll gives.

The ammo section replaces every list from AmmoLootSources.esp that the game still uses, so that plugin has no effect behind this one.

Power armor: it is placed by hand, so no store, container or prize list gives it. Each suit that an enemy or a fixed base game frame uses is one list. The lists behind random frames (`LL_Armor_Power_Set`, `LL_PowerArmor_*`) are empty, so any random frame still in the world is bare. One suit is still sold: the Atom Cats shop names `LL_Armor_Power_T60_Set_AtomCat` directly, and Duke wears the same list.

Not in the table: lists that enemies share with containers and stores (such as `LL_Weapons_Guns_Long` for super mutants), and outfits that name fixed items. Those shared lists still use the base game's one-item lists, so don't delete any of them.

The plugin replaces whole lists, so later edits to the same lists in WeaponBalance.esp have no effect. Edit the table instead.

Load it after GameBalance.esp and LeveledListFixes.esp, which edit some of the same lists. Neither is a master, so nothing enforces that.

Raiders have new odds. Every other group keeps the items and odds it had on 2026-12-24, so its rows are a starting point for later changes. Some guns now come in more or fewer builds than before. To add a gun, put it in a pool. To add an outfit, add its name to `names` and give it a weight in the row; a new plugin also goes in `masters`, in load order.

The raider lists also arm Forged, caravan guards, some settlers, Atom Cats and some Nuka-World gang members.
