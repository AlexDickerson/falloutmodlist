# Sight positions (IronManSights.esp)

Moves the camera behind 215 sight parts, so that the sight sits on the aiming line and as far from the eye as in the base game. No model or animation changes. Light plugin, overrides only.

- `moves.tsv`: how far each part moves the camera, in game units (1.43 cm). x = right, y = forward (the gun looks closer), z = up (the sight looks lower).
- `build.py <plugins folder> <base game folder> <output folder>` copies each part as it wins in the load order and adds the move to its aim offsets (properties 70, 71, 72). Rebuild after changing any plugin that edits these parts, and load it after all of them.

## Standard
Average eye-to-sight distance in the base game: long guns 16.5 cm (open sights) and 18.9 cm (reflex), handguns 37.6 cm and 45 cm. Only sights outside the base game's own range are moved. Handguns move back 8 units at most, because the arms move with the gun.

## Traps
- An offset can be "set" or "added" on a part. A set value replaces the gun's own, so the move is added to that value instead of a second property.
- The ACR has two sight places. Only the main one carries the move, or it would count twice.
- The AK parts are shared by several guns, so one value has to suit all of them.
- The game applies every "set" before every "add", whichever part comes first. Seen on the Colt N99: its dot sight sets a height, its barrel adds -1.8, and the sight is centered in game. So it needs no move.
- The Beretta 93R's three rail sights (`...Big`) look 1.1 to 1.2 too high in the drawings, but the one photographed is centered in game. Only their distance is changed.
- A part can carry other sights (the SVD's SAG rail does). Moving it moves them all, so it is left alone.
- The Mossberg 590 holds its right thumb just behind the eye, 1 unit below the aiming line. Moved back more than about 3 units, the camera looks at the hand (seen in game at 7.5).
