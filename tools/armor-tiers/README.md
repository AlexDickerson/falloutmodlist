# Armor tiers

Puts every armor rating in the list on one scale, because Damage Threshold subtracts armor from each hit:
0 none, 10 light, 30 medium, 50 heavy, 100 power armor. Creatures and robots use the same scale (`creatures.tsv`).

| File | What it does |
|---|---|
| `rules.py` | Tier of each armor record: a rule by body slot and old rating, then named exceptions |
| `build.py` | Writes `IronManArmorTiers.esp` (light, overrides only) and `armor-tiers.csv` |
| `enemies.py` | Changes physical armor in a built `IronManEnemyStats.esp`, in place, and writes `enemy-armor.csv` |
| `check.py` | Compares the plugin field by field with the records it overrides, then adds up what each NPC outfit wears |

## What the plugin does

- One layer carries the armor. Clothes worn under plates, masks, gloves, backpacks and power armor frames are 0.
- Armor in one piece fills the plate slots (41 to 45), so loose plates can't go on top. Not where an NPC outfit
  pairs it with loose pieces.
- "Medium" size attachments add 10 and "Heavy" ones 20, so leather goes 10, 20, 30 and metal or combat armor 30, 40, 50. Materials, linings and legendary effects no longer add armor. Ballistic weave adds 10.
- Every power armor piece is 100, whatever the model.
- Energy, fire, cryo, electric and radiation ratings, health and gun damage are untouched.

## Build

`PLUGINS` is a folder with every active plugin, `plugins.txt` and `strings/` (English string tables of the base game and
DLC). Plugins cut down to the record types `data.py` and `tools/outfits` read are enough; keep MSWP for the outfits.

    PLUGINS=in python3 build.py out
    PLUGINS=in python3 enemies.py in/IronManEnemyStats.esp out
    PLUGINS=in python3 check.py out

Then rebuild `tools/outfits` with `IronManArmorTiers.esp` in the folder and in `plugins.txt`, right before `IronManOutfits.esp`.

## Rules

- Load it after every armor mod, GameBalance, IronManDamageTypes and IronManGearScripts, and before IronManOutfits.
- Rebuild after an armor mod, GameBalance, IronManDamageTypes or IronManGearScripts changes. Before removing one of its
  masters, rebuild without that mod.
- Run `enemies.py` after every rebuild of IronManEnemyStats.
