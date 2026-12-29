# Test plain

A small flat plain made from rules and a seed. Nobody places anything by hand.

```
python -I plain.py <Fallout4.esm> <site folder> [--seed 1]
python -I ../sites/plugin.py <Fallout4.esm> <site folder> <out> --template <a terrain .BTR from the game>
```

In game: `coc IronManSite_Plain`.

- Grass: the game grows it from the ground textures (`BASE`, `PATCHES` in plain.py). Nothing places it.
- Shrubs, brambles, saplings, tufts, stones: seeded scatter with a minimum spacing and clumps with bigger plants near the middle (`PLANTS`).
- Seen in game 2026-12-28: grass and plants show. `DISTANT` was matched to the near ground there; the distant
  terrain is one speckled color, without patches.
- No navmesh, precombines or weather region. Grass has no distant version.
- `<out>` and `<site folder>` hold game data and stay out of the repo.
