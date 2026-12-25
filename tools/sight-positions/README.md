# Sight positions (IronManSights.esp)

Moves the camera behind 76 sight parts, so that the sight sits on the aiming line and as far from the eye as in the base game. No model or animation changes. Light plugin, overrides only.

- `moves.tsv`: how far each part moves the camera, in game units (1.43 cm). x = right, y = forward (the gun looks closer), z = up (the sight looks lower).
- `build.py <plugins folder> <base game folder> <output folder>` copies each part as it wins in the load order and adds the move to its aim offsets (properties 70, 71, 72). Rebuild after changing any plugin that edits these parts, and load it after all of them.

## Standard
Average eye-to-sight distance in the base game: long guns 16.5 cm (open sights) and 18.9 cm (reflex), handguns 37.6 cm and 45 cm. Only sights outside the base game's own range are moved. Handguns move back 8 units at most, because the arms move with the gun.

## Traps
- An offset can be "set" or "added" on a part. A set value replaces the gun's own, so the move is added to that value instead of a second property.
- The ACR has two sight places. Only the main one carries the move, or it would count twice.
- The AK parts are shared by several guns, so one value has to suit all of them.
- The Colt N99's dot sight sets its height and every N99 barrel adds -1.8. Without the barrel the sight measures 1.85 too low, so the game most likely counts both and the sight is fine. It is left alone.
- A part can carry other sights (the SVD's SAG rail does). Moving it moves them all, so it is left alone.
