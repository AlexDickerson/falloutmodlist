# Reload Rounds

The Model 1895's partial reload shows as many rounds going in as are missing. The game fills the gun whatever the animation shows; this only changes the animation.

The author's animation loads two rounds. The plugin plays that part again for every two more that are missing, so the standard 8-round magazine shows up to four pairs. An odd number of missing rounds shows one too many. The other magazines are left alone: the extended ones swap the whole box, and the stripper clip is a single push.

No animation file is changed. The plugin jumps within the gun mod's own file while it plays, and knows that file by its length (3.367 s), so another magazine's animation or a replaced file plays as it is. The gun is in `src/main.cpp`, the times in `src/Plan.h`.

Only the first-person graph (exactly `RootBehavior.hkb`, ignoring case) is eligible. Turning Reload Rounds off in the mod settings menu (MCM) cancels any repeats still due. Turning it back on leaves the interrupted reload alone. The log, `ReloadRounds.log`, names each jump.

Not yet tried in game.
