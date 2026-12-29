# Test plain

A small plain made from rules and a seed. Nobody places anything by hand.

```
python -I plain.py <Fallout4.esm> <Fallout4 - Materials.ba2> <Fallout4 - Meshes.ba2> <site folder> --textures <Data folder> [--seed 1] [--hills 200] [--bare-only]
python -I ../sites/plugin.py <Fallout4.esm> <site folder> <out> --template <a terrain .BTR from the game>
```

In game: `coc IronManSite_Plain`.

- Grass: the game grows it from the ground textures (`BASE`, `PATCHES` in plain.py). Nothing places it.
- Short, mid and tall grass are our own ground textures and grass records, on copies of the game's dried grass
  meshes (`GRASS`, shortgrass.py). The copies use the game's dry color, so a grass retexture does not change them.
  The ground under them uses copies of the game's own textures too (`GROUND`), in one shared texture set: with a set
  for each grass, squares of ground went black.
- Low plants and stones (`PLANTS`), dead trees, logs and rubble (`TALL`): seeded clumps, bigger ones near the middle.
- Hills: gentle noise, `--hills` units up and down. `--bare-only` leaves out hills, trees and clutter.
- Brambles and shrubs use copies of the game's own brown materials, so a plant retexture does not turn them green.
- Ruins are not made yet.
- No navmesh, precombines or weather region. Grass has no distant version.
- `<out>` and `<site folder>` hold game data and stay out of the repo.
