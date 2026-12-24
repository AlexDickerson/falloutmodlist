# Mod credits

`build.py` writes `IronMan_ModCredits.txt`, the table that lets the item card name the author of a mod. It ships with Item Card Info.

```
python build.py <IronManOutfits.esp>
```

It takes the plugins and their Nexus IDs from `modlist/`, and asks the Nexus for each mod's name and author (no key needed). Run it again after adding a gear mod or rebuilding the outfits.

- `extra.csv` holds plugins that are newer than the snapshot in `modlist/`. Remove its lines once the snapshot is refreshed.
- It prints the plugins without a Nexus mod. Today those are our own and the empty plugins of the merged asset mods.
- `AUTHORS` in the script separates names where a mod page runs them together. Pages that say "Me" get the uploader's name.
- Our outfits credit every mod whose models they use. Outfits made only from base game armor get no line.
