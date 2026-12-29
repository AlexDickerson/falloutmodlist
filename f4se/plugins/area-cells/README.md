# Area Cells

Test: while the player is in one of our areas, all of its cells are loaded and no others. An area is a list of cells and can have any shape. Everywhere else the game loads cells as usual.

First game test on 2026-12-28: exactly the listed cells load, the standard loader takes over when switched off, and saves made inside an area load with the whole area. One crash, see Animation sets.

- The lists are in `Data\F4SE\Plugins\AreaCells.txt`, so far Beacon Hill (44 cells) and Cambridge (113). Without a list, nothing is hooked.
- It switches only after a journey: coming from an interior, from another world, or more than one cell in one step. Walking off the list changes nothing, so that no cell goes from under the player.
- Where lists overlap, the area whose center is nearest wins.
- It needs `uExterior Cell Buffer` under `[General]` in the game's INI, at least 10 more than the largest list has cells. The game reads it only at the start. If it is too small, the log says so and the game loads as usual.

## Console commands

They take the place of three of Bethesda's own tests.

| Command | What it does |
| --- | --- |
| `AreaCellsStatus` | Every attached cell of the world, how that differs from the list, how long the last 600 frames took, and how many animation sets are loaded |
| `AreaCellsOff` | The game's own way of loading, from the next journey on |
| `AreaCellsOn` | Whole areas again, from the next journey on |

## How it works

The game keeps a square of `uGridsToLoad` x `uGridsToLoad` slots around a center cell. Nothing in it checks that the loaded cells form a square: that is only how a cell's slot is found from its coordinates. For an area, the square stays centered on the area, is large enough to reach every listed cell, and the slots of all other cells stay empty.

To switch, every cell is detached, those that the new area doesn't share are unloaded, the square gets its new size, and the game's normal full update fills it.

Objects fade out at the edge of the square as seen from its middle. In an area the player can be at one end and look to the other, so that distance is three times as large there.

## Animation sets

A set is what one kind of actor needs for one kind of gun with its own animations. The game can hold 127 at once. With all taken, it reads outside its memory and crashes (`BSSubBehaviorGraphSingleton::LoadSubGraph`). A whole area holds more armed people than the game expects: Cambridge alone needs about 110, and has needed more than 127.

The limit is there because each node of a set gets the number set * 512 + n, in 16 bits. Nothing takes that number apart again, it only has to be different from all others. So the plugin counts the nodes of a set when it has loaded, and gives it as many blocks of 128 numbers as it needs. There are 507 blocks, so with sets of up to 128 nodes there is room for 507, with 256 for 253. The set's own number no longer matters, and the plugin keeps the game's stack of them filled. A set's blocks are free again when the game deletes it.

If the blocks get scarce, a new set is refused, and the log says so. The actor then goes without those animations. `AreaCellsStatus` shows the sets loaded, the blocks left and how large the sets are.

[JOURNALISM](https://www.nexusmods.com/fallout4/mods/113281) by Jaymach raises the same limit and gave the idea that sets can share the 512. The code is our own. Never use both: they change the same code.

The game keeps cells in a buffer after they are detached, with their people. So on a switch the plugin unloads the old area, as the game does when it changes worlds.

## To find out

- How many animation sets and blocks each area needs.

- Whether the ground just past the edge has a step or a hole. Distant buildings stay over cells that aren't loaded, but the land there is drawn by a square distance.
- What a whole area costs in frame time.
