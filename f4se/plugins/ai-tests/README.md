# AI Tests

Plays scripted enemy AI tests by itself, records them and closes the game. It is a development tool. Keep it out of the Wabbajack list. [tools/ai-tests](../../../tools/ai-tests) has the scenarios, writes the plan, starts the game and judges the result.

- At startup it looks for `Documents\My Games\Fallout4\F4SE\AITests\plan.txt`. Without one, or with one whose date is over a minute old or in the future, it does nothing, and it hooks nothing. `run.ps1` keeps the date current while it waits, so a session that is cut short leaves nothing that a normal start would play. A plan runs once.
- From the main menu it goes straight to the killhouse, with a new default character in god mode. It never loads a save. The game's automatic saves are off until it closes.
- For each run it presses the killhouse's button, waits until all enemies are in place, goes through the steps and writes `trace.tsv`. Then it quits with `qqq`.
- Quests named in the plan don't start with the new game, such as those of SKK Fast Start and our Quick Start, which would move the player away. A message box that still appears is closed after 3 seconds.
- It gives up if the menu, the cell or the enemies don't appear, or if the combat clock stands still for 20 seconds, for example because of a message box. The last line of the trace gives the reason, where the player is and the open menus.

- A plan can be a `visit` instead: go to a cell, write `ready` to the trace and stay there for Console Bridge, until the file `stop.txt` appears next to the plan. [tools/game-slots](../../../tools/game-slots) uses this.

## Several copies

Off unless an environment variable is set. `tools/ai-tests/copies.ps1` sets them.

- `IRONMAN_COPY=n` lets the game start next to other copies and makes this one use `AITests\copy-n` for the plan and the trace. The game's only check is that it quits if it finds its own window. The window opens behind the others and never takes the focus or the mouse.
- `IRONMAN_DRAW_EVERY=n` draws the 3D scene only in every nth frame while in the killhouse; 0 is never. That also leaves out working out what is in view. Menus are still drawn. Whether enemies behave the same without it has to be compared, scenario by scenario.
- With either one, the trace gets a `frames` line about once a second: real seconds since the last one, frames, frames with the scene drawn, and the longest time between two frames in milliseconds.
- Three or more copies need xSE PluginPreloader switched off: with it, every third copy hung while F4SE loaded (4 of 4 starts, against none of 19 without it). Its `WinHTTP.dll` must also be out of the game folder.
- Tried on a Ryzen 7 9800X3D and an RTX 5080 (16 GB) at 720p: four copies hold about 60 fps, a fifth drops to about 30 at times. Not drawing halves the GPU load but saves no video memory.
- Our plugins write their logs to `AITests\copy-n` too, so `report.py` can judge each copy by its own `EnemyAwareness.log`. That takes builds with this in `shared/Startup.h`; an older one still writes to the shared folder. The logs of F4SE and other authors' plugins are shared.

`src/Plan.h` describes the plan and is tested without the game.

## Faster than real time

`src/Pace.h` lists the environment variables.

- `IRONMAN_FIXED_STEP=60` makes every frame count as exactly 1/60 s from the first test on, however long it really took. It sets the clamp of the game's main timer, as the game's own `iFPSClamp` does, so combat, animation and physics take the same steps as at 60 fps. The runner's own waits follow the game's time too.
- `IRONMAN_SPEED=n` allows at most n times real time. Needs the game's frame cap off: `InGameFPS` and `OutOfFocusFPS` 0 in High FPS Physics Fix, and no PrismaUI, which held a copy at 69 fps.
- `IRONMAN_PATHS=n` ties the pathfinding thread to the frames. The game builds one path at a time and sleeps in real time before the next. At 8 to 11 times real time enemies therefore waited about 9.5 game seconds for a path instead of 1.4 and mostly stood still.
- Tried with a step of 60 and 1 path per frame: one copy runs at about 6 times real time, four at 6, eight at 4. 168 fast `hole-up` fights matched 12 normal ones, and `shout` matched too. Other scenarios have to be compared before their fast results count.
- The main loop is held to 60 fps until the first test. Without that, 6 of 19 starts crashed in the graphics driver around the main menu, with it 0 of 14.
- Sound, music and a few clean-up timers still run in real time.
- The trace gets a `paths` line next to `frames`: real seconds, frames of the main loop, the most requests waiting, pauses of the pathfinding thread, milliseconds per pause, milliseconds a frame waited for paths.

## Trace

Tab-separated, times in seconds of the game's combat clock since the run started.

| Line | Fields |
| --- | --- |
| `suite` | what happened, local time |
| `run` | number, name, local time |
| `step` | time, what the plan did |
| `clock` | time, local time; only with a fixed step, because the two then drift apart |
| `player` | time, x, y, z, facing in degrees (0 north, clockwise) |
| `enemy` | time, ID, x, y, z, flags: `C` in combat, `F` fired since the last line, `D` dead, `-` none; facing |
| `end` | time, `done` or `invalid` |

There is a `player` line and one `enemy` line per enemy ten times a second.

Anything that can write the plan can run console commands in the game.
