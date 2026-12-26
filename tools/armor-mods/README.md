# Armor parts

Builds `IronManArmorMods.esp` (light, overrides only, loads right after `IronManArmorTiers.esp`):

- **Removed**: parts that only add protection and aren't a weight class (ballistic weave, asbestos and other resistance linings, Welded/Tempered/Improved, Synth materials, power armor models B to F), developer leftovers, and parts with a recipe or loose item that fit no armor in the load order.
- **Quarantined**: parts that break the setting (table `Q` in `plan.py`).
- Both lose their recipe and leave the leveled lists. The part records stay, so saves and default builds keep working. Deleting a line from `plan.py` and rebuilding brings a part back.
- **Protection numbers** (ballistic, energy, fire, cryo, electric) become 0 on every part that isn't a weight class. Radiation and poison protection stay.
- **Names**: `names.py`. "Color: Tan" becomes "Tan", "Visor - Red" becomes "Red Visor", "Belt: Disabled" becomes "No Belt". `looks.tsv` holds names that need a picture.

```
export PLUGINS=<folder with every active plugin, plugins.txt, loadorder.txt and strings/>
python3 plan.py <out>      # parts.tsv: verdict, reason and new name of every part
python3 build.py <out>     # the plugin and loose-items.tsv
python3 check.py <out>/IronManArmorMods.esp   # compares every field with the record it overrides
python3 options.py <out>   # options.tsv, input for the suit editor
```

In the game: `tools/game-checks/extra/armor_parts.py`.

Rebuild after any armor mod, `IronManArmorTiers.esp` or `IronManRecipes.esp` changes: the plugin holds copies of their records.
