# Sight positions (IronManSights.esp)

Moves the camera behind about 300 sight parts, so that the sight sits on the aiming line and as far from the eye as in the base game. It also sets the zoom of 30 long guns' open sights to 1.1, like the Modern Warfare II M4A1. No model or animation changes. Light plugin, overrides only.

- `moves.tsv`: how far each part moves the camera, in game units (1.43 cm). x = right, y = forward (the gun looks closer), z = up (the sight looks lower). `zoom` (property 49) replaces the part's own zoom; empty leaves it alone.
- A gun's own zoom record is left alone, because sights without a zoom of their own use it too. The zoom goes on the open sight, or on the part that means "no optic" (the G3's `RailNo`, the SVD's empty dovetail rail).
- `build.py <plugins folder> <base game folder> <output folder>` copies each part as it wins in the load order and adds the move to its aim offsets (properties 70, 71, 72). Rebuild after changing any plugin that edits these parts, and load it after all of them.

## Standard
Average eye-to-sight distance in the base game: long guns 16.5 cm (open sights) and 18.9 cm (reflex), handguns 37.6 cm and 45 cm. Only sights outside the base game's own range are moved. Handguns move back 8 units at most, because the arms move with the gun.

## Ring sights
Alex wants the opening around the front sight to look as big as on the Modern Warfare II M4A1: 5.9% of the screen's height, at 1.1x zoom. So a gun with a ring for a rear sight gets the distance that makes its own ring that big, instead of the average above. Anything from 5.0% to 6.9% is left alone. The eye stays 9 cm away at least, and 3.5 cm clear of the stock and receiver (the Handmade Scout Rifle stops short for that); rings still too small there get up to 1.3x zoom. Left out: the Combat Rifle family (its ring sits above the aiming line and the part is shared), the SPAS-12, the Missile Launcher and dakmac's twin in mac10.esp (no part to carry the move).

The tip of the front post should sit in the middle of the ring, as on the M4A1. `z` does that: moving the camera up lowers the ring much more than the post. It also moves the post off the point of aim, by at most 0.4% of the screen's height here. Guns that need more keep their view (Bozar, Lever Action Rifle, SPAS-12, Colt 715-P) or get only part of it (FAMAS, MSBS Grot); they would need another sight model.

## Traps
- An offset can be "set" or "added" on a part. A set value replaces the gun's own, so the move is added to that value instead of a second property.
- The ACR has two sight places. Only the main one carries the move, or it would count twice.
- The AK parts are shared by several guns, so one value has to suit all of them.
- The game applies every "set" before every "add", whichever part comes first. Seen on the Colt N99: its dot sight sets a height, its barrel adds -1.8, and the sight is centered in game. So it needs no move.
- The Beretta 93R's three rail sights (`...Big`) look 1.1 to 1.2 too high in the drawings, but the one photographed is centered in game. Only their distance is changed.
- A part can carry other sights (the SVD's SAG rail does). Moving it moves them all, so it is left alone.
- The Mossberg 590 holds its right thumb just behind the eye, 1 unit below the aiming line. Moved back more than about 3 units, the camera looks at the hand (seen in game at 7.5).
- The Colt 715 and 715-P sit 0.26 right, about 0.95 farther and 0.78 higher in game than their files say, with every open sight. The cause is unknown. Their rows in `moves.tsv` cancel that offset (seen to work in game), so drawings of these guns look wrong with the rows applied. The short scope is centered without it.
- Rows with an `x` or an odd third decimal come from game pictures, not from drawings: the drawings are up to 10 pixels off at 1280x720.
- The M1 Garand's open sights bring a slot of their own for zoom (`0x Zoom` adds 1.05). The game adds that to the zoom of the sight, so the sight itself must not have one: 1.17 + 1.05 made the view twice as big. The zoom sits on that part. No other gun with a zoom in `moves.tsv` has such a slot.
