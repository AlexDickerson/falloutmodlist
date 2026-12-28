# Reload Rounds

A partial reload shows as many rounds going in as are missing. The game fills the gun whatever the animation shows; this only changes the animation.

| Gun | Rounds missing | What plays |
| --- | --- | --- |
| SKS, 10-round magazine | 1 to 5 | The push off the stripper clip stops that many rounds deep, then the clip is pulled away |
| SKS | 6 or more | The author's partial reload, which pushes about six |
| Model 1895, standard magazine | 3 or 4 | The loading of two rounds plays twice |
| Model 1895 | 1 or 2 | The author's partial reload |

No animation file is changed. The plugin jumps within the gun mod's own file while it plays, and knows that file by its length (SKS 5.000 s, 1895 3.367 s), so another magazine's animation or a replaced file plays as it is. The guns and times are in `src/main.cpp` and `src/Plan.h`.

The switch is in the mod settings menu (MCM) under Reload Rounds. The log, `ReloadRounds.log`, names each jump.

Not yet tried in game.
