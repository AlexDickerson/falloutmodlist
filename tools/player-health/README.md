# Player health

Builds `IronManPlayerHealth.esp`. The player's health is a fixed multiple of a human enemy's 100, at every level.

- The value to tune is `MULTIPLE` in `build.py`, or the third argument. In xEdit it is the Health property of the `Player` NPC: 100 times the multiple, minus the 40 that comes from the human race.
- Three game settings are 0, so Endurance and levels add nothing: `fAVDHealthStartEndMult`, `fHealthEnduranceMult` and `fHealthEnduranceOffset`. The game's formula, from its settings and records, is 80 + 5 x Endurance, plus 2.5 + Endurance / 2 per level.
- Perks that raise health (Life Giver) still add theirs.
- Armor and damage are the same for the player and enemies, so the multiple is also how much longer the player lasts.

```
python build.py <Fallout4.esm> <output folder> [multiple]
```

The game stores the player's health in the save, so a changed value may need a new game.
