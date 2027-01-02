# Distant Gunfire

Keeps rapid gunfire at full volume when the sound takes time to reach you. Goes with `IronManGunfireEcho.esp`, which makes enemy shots arrive late with distance. Without that plugin it changes next to nothing.

## The problem

Each time a gun fires, the game fades out the sound of its previous shot over half a second. With travel time, that previous shot may not have started yet: at 100 m it waits 0.29 s, while an automatic rifle fires every 0.08 s. The game starts the fade anyway, so by the time the shot is heard it is already about 17 dB down.

## How it works

Checked in a disassembly of 1.10.163, not yet in the game. The audio thread leaves a fade in its queue until the sound is loaded, bit 4 of the flags at `BSGameSound+98`. The plugin changes one byte at `1ACF2E9` so that it waits for bit 8 instead, which the game sets when a sound is told to play. This applies to every sound in the game, but only a sound that is faded before it starts behaves differently.

It has no settings. `DistantGunfire.log` in the F4SE log folder says whether the change was made. If the game's code isn't as expected, nothing is changed.
