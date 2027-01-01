# Magazine Windows

A magazine with a window empties as its gun is fired.

- The rounds go from the bottom of the stack and the follower rises under the last one, as in a real magazine. Nothing is stretched.
- The M4A1's window drains evenly (an `even` line in the data file): a full magazine fills it, any round loaded shows in it and an empty one shows nothing. A 12-round magazine shows it a bit under half full, which is not where the rounds would sit.
- Without an `even` line, one round fired is one round less, at the place it would sit. A 30-round magazine in a window that shows its 14th to 30th round then looks empty below about 13. The see-through G36 is like this, as its whole stack shows.
- With Magazines 0.9.0 the count excludes one chambered round on supported guns. Without its optional export the count is the loaded total, never a count of shots, so a loaded save, a part-full magazine and a tactical reload are right.
- During a reload the gun's own magazine keeps its old count until it is far from the gun, and then shows the new one. The second magazine of the reload animation shows the new one from the start. The new count comes from Magazines 0.8.0 (`Magazines_NextRounds`), asked as the reload starts, so a part-used spare comes in with its own count. Without that call, the new magazine shows the smaller of the capacity and what you carry until the game fills the gun.
- A change of ammo empties the gun before the reload starts; the magazine that goes out keeps its old count.
- Only the player's first person view.
- Two magazines so far: the Standard Magazine of the Winchester M4A1 (MWIIM4.esp), and the HK G36's own 30-round magazine, which the tool makes see-through, with every round, a follower and a spring inside.

## The model and the data file

The plugin changes only magazines that [tools/magazine-windows](../../../tools/magazine-windows) has prepared: a copy of the magazine model, and `F4SE/Plugins/IronMan_MagazineWindows.txt` that names the shapes of the rounds, from how many rounds each shows, and where the follower goes. Both are written on the PC, because the models belong to their authors and aren't in this repository. Without the file, nothing is hooked. A model that isn't prepared has none of the named shapes and is left alone.

## How it works

A prepared model has a shape for each round that can be seen. The plugin hides the ones past what is loaded and moves the follower by the data file's line for that many rounds. A dark strip that the tool adds in the middle of the magazine body takes the place of the view through the window where there are no rounds. Each shape of a round is a draw call, about 20 for each of the two magazines, in first person only.

Drawing fewer triangles of a single shape would cost none, but in the game a shape whose `BSTriShape::numTriangles` is lowered isn't drawn at all.

| Hook | Use |
| --- | --- |
| `PlayerCharacter::Update` | Reads the rounds loaded and sets the shapes of the first person body |

`MagazineWindows.log` has a line for each change of what a magazine shows.

## Limits

- Below about 13 rounds the window is empty.
- A magazine that holds more than its model has rounds shows full until the rest fits.
- Magazines from IronManSharedParts aren't prepared.
