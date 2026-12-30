# Area Cells

Test: while the player is in one of our areas, all of its cells are loaded and no others. An area is a list of cells and can have any shape. Everywhere else the game loads cells as usual.

First game test on 2026-12-28: exactly the listed cells load, the standard loader takes over when switched off, and saves made inside an area load with the whole area. One crash, see Animation sets.

- The lists are in `Data\F4SE\Plugins\AreaCells.txt`, so far Beacon Hill (47 cells) and Cambridge (126). Without a list, nothing is hooked.
- It switches only after a journey: coming from an interior, from another world, or more than one cell in one step. Walking off the list changes nothing, so that no cell goes from under the player.
- Where lists overlap, the area whose center is nearest wins.
- It needs `uExterior Cell Buffer` under `[General]` in the game's INI, at least 10 more than the largest list has cells. The game reads it only at the start. If it is too small, the log says so and the game loads as usual.

## Console commands

They take the place of seven of Bethesda's own tests.

| Command | What it does |
| --- | --- |
| `AreaCellsStatus` | Every attached cell of the world, how that differs from the list, how long the last 600 frames took, and how many animation sets are loaded |
| `AreaCellsOff` | The game's own way of loading, from the next journey on |
| `AreaCellsOn` | Whole areas again, from the next journey on |
| `AreaCellsWater` | Writes to the log what the graphics card is given for the water in view (`src/WaterCapture.h`) |
| `AreaCellsDry` | Turns a guard on or off: the camera only counts as under water below the surface |
| `AreaCellsEdge` | Turns drawing distant water like near water off or on, from the next journey on |
| `AreaCellsWatch` | Looks at the game's threads every 8 ms until it is called again, then writes to the log what each was running and what it waited for, as call trees (`src/FrameWatch.h`) |

## How it works

The game keeps a square of `uGridsToLoad` x `uGridsToLoad` slots around a center cell. Nothing in it checks that the loaded cells form a square: that is only how a cell's slot is found from its coordinates. For an area, the square stays centered on the area, is large enough to reach every listed cell, and the slots of all other cells stay empty.

To switch, every cell is detached, those that the new area doesn't share are unloaded, the square gets its new size, and the game's normal full update fills it.

`uGridsToLoad` itself holds the size of the square, and the game saves its settings when it closes. So the plugin has it write the standard size, or the next start would use the area's size everywhere. 0.8.0 didn't, and left 15 in `fallout4prefs.ini`.

Objects fade out at the edge of the square as seen from its middle. In an area the player can be at one end and look to the other, so that distance is three times as large there.

## Distant ground

The game draws the distant ground under the loaded cells too, and lowers it there by 3.3 m so that it doesn't show through. It does that in one rectangle, the whole square. Over the empty slots of an area the distant ground is all there is, and lowered it sank below the water.

So the plugin gives each piece of distant ground a rectangle of its own. The pieces are blocks of 4x4 cells that start at multiples of 4 (larger ones farther away), and one piece can only have one rectangle. The listed cells of a block should therefore form a rectangle: add a cell or two where they don't. The log names the number of `uneven pieces of ground`. In those, distant ground may show through the real one.

The game hides distant water over a loaded cell once that cell's precomputed visibility is in use, but turns that on only after the check, and corrects it at the next move of the square. An area doesn't move, so the plugin has the game check again when the number of such cells has changed.

The game draws distant water without looking through it, so it is paler, and a hard edge shows where the loaded cells end. The plugin gives the nearest pieces (4x4 cells) the settings of a loaded cell's water, and the edge is gone. `AreaCellsEdge` turns that off.

White, burnt-out water in the test pictures came from the test: the game took the camera to be under water, because a console command had lifted the player out of the river. `AreaCellsDry` turns on a guard against that, for the checks.

## Animation sets

The game can hold 127 sets of animations at once and crashes beyond that. A whole area holds more armed people than the game expects: Cambridge alone needs about 110, and has needed more than 127. The fix is in [Engine Fixes](../engine-fixes/README.md) 0.10.0 (`bAnimationSets`), and this plugin needs it. Without it the log warns, and Cambridge can crash. `AreaCellsStatus` shows the sets loaded.

The game keeps cells in a buffer after they are detached, with their people. So on a switch the plugin unloads the old area, as the game does when it changes worlds.

## Textures

Loading a whole area queues so many uploads that the game can mix up the data of textures, which crashes the graphics driver. The fix is in Engine Fixes 0.14.0 (`bTextureUploads`), and this plugin needs it.

## To find out

- Why the frame rate drops at the entrance of the Cambridge Police Station while processor and graphics card idle.
- What a whole area costs in frame time while walking and fighting. Standing still in Cambridge it was 0 to 1.3 ms.
