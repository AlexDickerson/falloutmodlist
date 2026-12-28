# Area Cells

Test: while the player is in one of our areas, all of its cells are loaded and no others. An area is a list of cells and can have any shape. Everywhere else the game loads cells as usual.

Nothing of this has run in the game yet.

- The lists are in `Data\F4SE\Plugins\AreaCells.txt`, so far Beacon Hill (44 cells) and Cambridge (113). Without a list, nothing is hooked.
- It switches only after a journey: coming from an interior, from another world, or more than one cell in one step. Walking off the list changes nothing, so that no cell goes from under the player.
- Where lists overlap, the area whose center is nearest wins.
- It needs `uExterior Cell Buffer` under `[General]` in the game's INI, at least 10 more than the largest list has cells. The game reads it only at the start. If it is too small, the log says so and the game loads as usual.

## Console commands

They take the place of three of Bethesda's own tests.

| Command | What it does |
| --- | --- |
| `AreaCellsStatus` | Every attached cell of the world, how that differs from the list, and how long the last 600 frames took |
| `AreaCellsOff` | The game's own way of loading, from the next journey on |
| `AreaCellsOn` | Whole areas again, from the next journey on |

## How it works

The game keeps a square of `uGridsToLoad` x `uGridsToLoad` slots around a center cell. Nothing in it checks that the loaded cells form a square: that is only how a cell's slot is found from its coordinates. For an area, the square stays centered on the area, is large enough to reach every listed cell, and the slots of all other cells stay empty.

To switch, every cell is detached, the square gets its new size with the game's own function for that, and the game's normal full update fills it.

Objects fade out at the edge of the square as seen from its middle. In an area the player can be at one end and look to the other, so that distance is three times as large there.

## To find out

- Whether the ground just past the edge has a step or a hole. Distant buildings stay over cells that aren't loaded, but the land there is drawn by a square distance.
- What a whole area costs in frame time.
- Saving and loading inside an area.
