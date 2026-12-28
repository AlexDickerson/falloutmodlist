# Encounter sites

Cuts a round piece of the Commonwealth into a worldspace of its own, makes up the country around it, and builds
the plugin with its distant terrain. File layout: `/mnt/project-files/encounter-sites/FORMAT.md`.

```
python -I cut.py <Fallout4.esm> <site> --name "Mayoral Shelter" --center -101204 -15323 [--radius 7000]
python -I generate.py <Fallout4.esm> <site> [--seed 1]
python -I plugin.py <Fallout4.esm> <site> <out> --template <a terrain .BTR from Fallout4 - Meshes.ba2>
```

`<out>` is laid out like a mod's Data folder. In game: `coc IronManSite_MayoralShelter`.

- Only plugin.py is needed for ground made elsewhere. A site folder is then `site.json` (id, name, worldspace,
  center, radius, arrival, doors: []), `objects.json`, `terrain.json` with the two height grids, and if wanted
  paint.json. FORMAT.md in the project's shared folder has the fields; lod.py draws the distant land.
- For a place laid out from scratch, `cut.py --blank` keeps only the doors, on flat ground. Write your own
  `terrain_near.bin` before generate.py, and move a door through `plan.json` (remove it, add it with the same id).
- `paint.json` (`{"base": LTEX, "layers": [LTEX...]}`) with `paint_near.bin` (uint8, layers x rows x cols on the near
  grid) paints every near cell, in place of the game's own ground textures.
- The plugin also points the site's interior exits at the new world, so it is for testing only.
- Game data: `<site>` and `<out>` never go into the public repo.
- Roads carry on from the rim in slow bends. To draw them yourself, give `plan.json` `"roads": [[[x, y], ...]]` before
  running generate.py.
- Not made yet: navmesh (nobody can path outdoors), precombines, map, weather region.
