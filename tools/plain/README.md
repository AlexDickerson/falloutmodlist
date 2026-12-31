# Test plain and forest

A small plain made from rules and a seed. Nobody places anything by hand.

```
python -I plain.py <Fallout4.esm> <Fallout4 - Materials.ba2> <Fallout4 - Meshes.ba2> <site folder> --textures <Data folder> [--seed 1] [--hills 600] [--bare-only]
python -I ../sites/plugin.py <Fallout4.esm> <site folder> <out> --template <a terrain .BTR from the game>
python -I objectlod.py <Data folder> <site folder> <out> <LODGenx64.exe>
```

In game: `coc IronManSite_Plain`.

`--kind forest` makes the forest instead (forest.py, `coc IronManSite_Forest`): trees, undergrowth and leaf litter,
with bare trails from the arrival point to clearings, shacks in some of them.
Every full-grown tree gets a root piece and a few tufts, leaves, stones or a sapling at its foot (`forest.rings`,
also in painted forest zones), so no trunk just stops in the dirt. Trails end short of the shacks.
The whole floor grows the same grass as those tufts, in the game's dry color; plugin.py keeps at most ten grass
types in a quarter of a cell, dropping the thinnest paint layer where zones blend.

`--map <folder>` fills a painted map instead: zones of any shape (plain, forest, suburb), roads and an optional
height map. painted.py describes the folder. Paved roads along x or y are straight runs in 1024 steps. A paved road at
any other angle is a free line: smoothed and laid in gently curving pieces (curve.py bends the straight road mesh;
they have no collision, so the ground comes up under them). It gets no junctions with other roads. Where straight runs meet, the game's junction
pieces go in (three or four ways) and its curve at a corner, with half-length roads running onto them. Suburb
zones also lay their own streets, parallel ones with cross streets between; `"streets": false` in a legend entry
turns that off.

A `town` zone is a small town's downtown: a main street along the zone with shops close to it, mostly wall to wall, a
diner at one end, a gas station at the other and houses on the streets behind. Its streets curve gently and junctions
stand on straight stretches. A free paved line through the zone becomes the main street. The shops are copies of
places in the game (town.py `DESIGNS`, a box on the game's map each); where the game has no exterior for a kind of
shop, a plain front gets one of the game's signs.
The fronts are shells made to stand against another building, so behind each is one flat wall. town.py `BACKS`
names those walls by shell, and `back` puts the game's add-on pieces on them: rows of windows, a back door with its
frame, a wall unit and some litter, swapped and thinned by the design's name. A new shell needs its line in `BACKS`.

Suburb houses are no higher than `suburb.TALLEST`, not city brick and not on posts over water; a
porch sets which side is the front, and each lot takes the least used house that fits. Heights are level under all
paved roads and lots. Which side of each house design goes to the street was judged from pictures of its four
sides (`suburb.FRONTS`; `suburb.BROKEN` leaves out designs that stand wrong). yards.py then lays a lot around every
house: picket or board fences with fallen stretches, an open gate and a footpath up to the house, a mailbox, a shed
where one fits, a few things behind, and dead growth on the ground no lot took. `terrain_hand.bin` in the
site folder overrides the heights.

```
python -I plain.py <Fallout4.esm> <Materials.ba2> <Meshes.ba2> <site folder> --textures <Data folder> --map <map folder>
```

`--kind suburb` makes a street (suburb.py, `coc IronManSite_Suburb`): the game's rural road pieces, up to eight of its
houses on level lots along both sides, facing the street, with poles, lamps and wrecked cars.

- Grass: the game grows it from the ground textures (`BASE`, `PATCHES` in plain.py). Nothing places it.
- Short, mid and tall grass are our own ground textures and grass records, on copies of game grasses (`GRASS`:
  mesh, size, density; shortgrass.py). Tall grass uses other meshes than short and mid, warmed in color (`WARMER`).
  Bare soil is a texture of our own too (`BASE`), with thin tufts and twigs. The copies use the game's
  own colors, so a grass retexture does not change them.
  The ground under them uses copies of the game's own textures too (`GROUND`), in one shared texture set: with a set
  for each grass, squares of ground went black.
- Low plants and stones (`PLANTS`), dead trees, logs and rubble (`TALL`): seeded clumps, bigger ones near the middle.
- Hills: broad noise with smaller rolls, scaled by `--hills`. `--bare-only` leaves out hills, trees and clutter.
- Brambles and shrubs use copies of the game's own brown materials, so a plant retexture does not turn them green.
- Distant objects (objectlod.py): past the loaded cells the game draws only object LOD. The script writes the list
  xEdit's "Generate LOD" would export and runs LODGen.exe on it (it comes with xEdit, in `Edit Scripts`), so ruins
  and dead trees are seen from far off. Pieces with no LOD model of the game's are drawn with their full model;
  small things are left out. No atlas. Run it after every plugin.py.
- Distant ground: `distant.bin` carries the grass patches past the loaded cells (`SOIL`, `TINT`), one texture per
  distant block, so nothing repeats.
- Hand work survives a rebuild: sculpted heights go in `<site folder>/terrain_hand.bin` (grid and format of
  terrain_near.bin, absolute units), placed and removed objects in `plan.json`. This script writes neither. Ids of
  generated objects stay the same for the same seed and rules; a changed rule can renumber them.
- Ruins (ruins.py, `--ruins` of them): groups of house, shack and small town pieces copied whole from the game's
  map, with their debris and furniture. Rules find the groups (19 pass, 14 of them may be chosen: not ones cut off
  a bigger building, nor mostly industrial ones; skeletons stay behind), the seed picks which, where and which way
  they face. The ground under each is leveled and has no grass. No navmesh or loot.
- No navmesh, precombines or weather region. Grass has no distant version.
- `<out>` and `<site folder>` hold game data and stay out of the repo.

Where a built zone (suburb, town) meets forest or plain, border.py softens the edge, for any painted shape: from
the distance to the painted line, shifted by noise, trees get sparser and smaller toward the houses (`RAMPS`), young
trees, saplings and shrubs stand in front of the wood (`FRINGE`), the forest floor breaks up into open-ground grass,
and tall grass thins. A line of picket and board fences with hedges, shrubs and gaps (`RUNS`) follows the edge. It
stays off roads, paving, buildings and yard lots, no piece's rectangle overlaps another standing piece, and growth it
would cut through is dropped. The measures come from the game's Sanctuary.

Town streets get sidewalks (sidewalk.py): the game's curb pieces along both sides, round corner pieces where streets
meet, slabs from the curb out to whatever stands beside the street, and parking meters in front of the shops. The
pieces are straight, so they keep their collision; on a curve they overlap. greeble.py then dresses every shop on its own:
short pipe runs, air conditioners, fuse boxes and standpipes on the walls, vents on the roofs, and behind the shops
that are no homes a back lot of dumpsters, trash cans, pallets, crates and barrels against the wall. A piece goes only
where its box cuts none of the building's triangles, covers no window, door or other piece, leaves the way out of
every door free, stands in no neighbor and, on the ground, on no sidewalk or road; the build prints how many
placements were turned down and why. Concord's well pump is taken off the brick block and
not used. A wall piece needs a flat stretch of wall
its own size with a margin, measured on the shop's meshes. Back windows are clean, broken, plywood or nailed up with boards
(town.py `window`). The game does not show changes to the window's glass, so windows.py paints the damage into copies of the
frames' picture.
