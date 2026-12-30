# Magazine Windows

A magazine with a window empties as its gun is fired.

- One round fired is one round less. The top of the stack stays where it is, rounds go from the bottom and the follower rises under the last one, as in a real magazine. Nothing is stretched: a 30-round magazine shows its 14th to 30th round in the window when full, and below about 13 rounds the window is empty.
- The count is what is loaded in the gun, never a count of shots, so a loaded save, a part-full magazine and a tactical reload are right.
- During a reload the gun's own magazine keeps its old count until it is far from the gun, and then shows the new one. The second magazine of the reload animation shows the new one from the start. The new count comes from Magazines 0.8.0 (`Magazines_NextRounds`), asked as the reload starts, so a part-used spare comes in with its own count. Without that call, the new magazine shows the smaller of the capacity and what you carry until the game fills the gun.
- A change of ammo empties the gun before the reload starts; the magazine that goes out keeps its old count.
- Only the player's first person view.
- So far one magazine: the Standard Magazine of the Winchester M4A1 (MWIIM4.esp).

## The model and the data file

The plugin changes only magazines that [tools/magazine-windows](../../../tools/magazine-windows) has prepared: a copy of the magazine model, and `F4SE/Plugins/IronMan_MagazineWindows.txt` that says which shape holds the rounds, how many triangles one round has and where the follower goes. Both are written on the PC, because the models belong to their authors and aren't in this repository. Without the file, nothing is hooked. A model that isn't prepared has none of the named shapes and is left alone.

## How it works

The rounds of a prepared model are one shape whose triangles are in order from the top of the stack to the bottom. The plugin lowers the shape's triangle count (`BSTriShape::numTriangles`), so the lowest rounds aren't drawn. That adds no shape and no draw call, and each copy of the model in the game has its own count. With none left the shape is culled. The follower's shape is moved and turned by the data file's line for that many rounds. A dark strip that the tool adds in the middle of the magazine body takes the place of the view through the window where there are no rounds.

| Hook | Use |
| --- | --- |
| `PlayerCharacter::Update` | Reads the rounds loaded and sets the shapes of the first person body |

`MagazineWindows.log` has a line for each change of what a magazine shows.

## Limits

- The count in the window changes after the frame the shot is fired in, and the empty-looking range starts at about 13 rounds.
- A magazine that holds more than its model has rounds shows full until the rest fits.
- Magazines from IronManSharedParts aren't prepared.
