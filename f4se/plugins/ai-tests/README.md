# AI Tests

Plays scripted enemy AI tests by itself, records them and closes the game. It is a development tool. Keep it out of the Wabbajack list. [tools/ai-tests](../../../tools/ai-tests) has the scenarios, writes the plan, starts the game and judges the result.

- At startup it looks for `Documents\My Games\Fallout4\F4SE\AITests\plan.txt`. Without one, or with one whose date is over a minute old or in the future, it does nothing, and it hooks nothing. `run.ps1` keeps the date current while it waits, so a session that is cut short leaves nothing that a normal start would play. A plan runs once.
- From the main menu it goes straight to the killhouse, with a new default character in god mode. It never loads a save. The game's automatic saves are off until it closes.
- For each run it presses the killhouse's button, waits until all enemies are in place, goes through the steps and writes `trace.tsv`. Then it quits with `qqq`.
- Quests named in the plan don't start with the new game, such as those of SKK Fast Start and our Quick Start, which would move the player away. A message box that still appears is closed after 3 seconds.
- It gives up if the menu, the cell or the enemies don't appear, or if the combat clock stands still for 20 seconds, for example because of a message box. The last line of the trace gives the reason, where the player is and the open menus.

`src/Plan.h` describes the plan and is tested without the game.

## Trace

Tab-separated, times in seconds of the game's combat clock since the run started.

| Line | Fields |
| --- | --- |
| `suite` | what happened, local time |
| `run` | number, name, local time |
| `step` | time, what the plan did |
| `player` | time, x, y, z |
| `enemy` | time, ID, x, y, z, flags: `C` in combat, `F` fired since the last line, `D` dead, `-` none |
| `end` | time, `done` or `invalid` |

There is a `player` line and one `enemy` line per enemy ten times a second.

Anything that can write the plan can run console commands in the game.
