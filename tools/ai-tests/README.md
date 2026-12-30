# Enemy AI tests

Tests the enemy AI in the real game, without anyone playing. The [AI Tests plugin](../../f4se/plugins/ai-tests) plays each scenario in the [killhouse](../killhouse) and records every enemy, and a report says which behaviors worked. Dev only.

| Scenario | What happens | What must follow |
| --- | --- | --- |
| `quiet` | The player stands hidden in the control room | Nobody notices |
| `gunshot` | A shot in the front yard | Enemies come. The base game does this, so a failure means the test setup is wrong |
| `shout` | An unarmed spotter finds the player in a closed room | Others in the house join after the shout and before any shot; the outpost doesn't |
| `silenced` | The spotter dies before it can shout | Nobody else learns anything before they hear the fall or find the body |
| `search` | The player is seen, runs to the control room and disappears | Enemies come in, through both doorways, and search for at least 75 seconds |

Three more play only when named with `--only`, and take a few minutes: `glimpse` (seen for a moment, then gone: they search for at least 75 seconds), `noise` (a shot and nobody to be seen: everyone gives up within 30 seconds) and `two-groups` (the outpost sees the player, the house only hears a shot: the first search on, the others give up).

The next ones play only when named, too. They check goals: what good enemies would do, agreed on as plays in the killhouse. A goal says `REACHED` or `NOT YET` and never fails a session.

| Scenario | What happens | The goal |
| --- | --- | --- |
| `shout`, above | | The others react one after another, over 0.5 to 2.5 s |
| `hole-up` | The player is seen, runs to the control room and stays | They cover both doorways, wait 8 to 20 s, and come in through both within 2 s |
| `shoot-and-hide` | The player is seen in the corridor, backs out, fires three times in the front yard and hides around the corner | One fires while two others leave the house another way |
| `vanish` | The player is seen in the back room, runs to its south door and is gone | They enter that room through two doors and check at least 6 of the 8 small rooms |
| `quiet-kill` | The player kills one through the south door with a suppressed gun and slips away | The body raises the alarm, four doors are held 10 s later, and nobody heads for the player. Runs with nobody within 11 m of the fall don't count for the first two |
| `chase` | The player is seen and runs out the back to the empty outpost | Somebody follows that far. Shows whether something holds enemies near their place |

## Run

```
python scenarios.py --out plan.txt
.\run.ps1 -Mo2 "<folder>\ModOrganizer.exe" -Plan plan.txt -Out results\0.3.1
python report.py results\0.3.1 --before results\0.3.0
```

- `--only shout --repeat 3` makes a short plan. `--group gunners` uses Gunners.
- `--copies 4` shares the runs out over plan-1.txt to plan-4.txt, for several copies of the game at once. `report.py` takes the folder that holds copy-1 to copy-4 and reports them as one session.
- The mod list needs Killhouse, AITestRunner, F4SE and Enemy Awareness on. `run.ps1` starts the entry named `F4SE` in Mod Organizer; `-Executable` picks another.
- `run.ps1` doesn't start while the game runs, and stops only a game it started, after 7 minutes without a new recorded line.
- A session never saves. Pass `-Saves <folder>`, more than one separated by commas, to have the script check that no save file was added, changed or removed.
- Other threads test on the same PC, so claim a slot first and run the plan with [game-slots](../game-slots), which does what `run.ps1` and `copies.ps1` do.
- The PC can't be used for playing meanwhile. The game may need its window in front.

## Faster

```
python fast.py --slots "<shared slot folder>" --as "<thread title>" --for "0.8.19, 200 hole-ups" --plan plans --out results\0.8.19-fast --copies 2
python report.py results\0.8.19-fast
```

Each copy, three at most, then plays at about 6 times real time, without drawing the world, with the lowest graphics (`fast.json`) and without PrismaUI. Every frame counts as exactly 1/60 s, so the AI takes the same steps as at 60 fps; [the plugin](../../f4se/plugins/ai-tests) says how. Nothing is installed for it: the copies get [a list of their own](../game-slots). It needs AITestRunner 0.5.2; until that is installed, give its folder with `--runner`. `--list changes.json` plays an unfinished build: your own changes to the mod list, in the format of `game.py claim --list`, are added to these. `--within 10` promises that the session is over in 10 minutes, so it may [fill the gap before an install](../game-slots).

- Checked against normal speed: `hole-up` (168 fast fights, 12 normal ones), `vanish` (12 and 9) and `shout`. Compare any other scenario with `--normal` before you trust its fast result.
- Compare two builds at the same speed, not one fast and one normal.
- Count fire as a share of the rows or as time, not as a number of rows: a fast run writes about 15% more rows per game second.
- A squad starts its search 0.6 to 1 game second later in a fast run, probably because Enemy Awareness plans on a thread of its own in real time. Don't judge reactions within a second at speed.
- Sound, voice lines and the interface run in real time, so test those at normal speed.
- On the PC, AI tests of all threads together use at most three copies, so that other work has one. On the [server](../game-slots/SERVER.md#enemy-ai-tests) they may use all four while nothing else waits.
- Three chance choices per fight (`trial:` line in EnemyAwareness.log, Enemy Awareness 0.9.3): `python draws.py <copy folder> ...` compares on against off for each. `--lines <copy folder>` checks that every fight has the line without showing results. The analysis plan is at the top of the script.

## Reading the result

The game's AI is partly random, so each scenario runs several times and a check passes when enough of those runs do (`share` in `scenarios.py`). A change of one run between two builds means nothing; repeat that scenario more often to be sure. `NO RESULT` means that more than half the runs didn't go as set up, for example because the spotter shouted before it was killed.

## Plan against game

`plays/plays.json` holds the plays: how good enemies should answer six things a player does, drawn on the killhouse as places over time. `overlay.py` lays recorded runs over a play and says how far they are from it:

```
python overlay.py --out page.html --runs hole-up=results/<session> --runs shoot-and-hide=results/<session>
```

The page plays both at once. The report has two kinds of numbers. A mark is something that should have happened by some second, such as someone outside the south doorway by 4 s. The gap is the mean distance between the planned places and the enemies, each place given to the enemy that suits it best, so it doesn't matter who does which job. To compare another play, add a scenario that moves the player as the play does, then `marks` and `start` to the play. Every scenario with a play's name in `plays.json` can be compared. `--sim` does the same with runs of the simulator in `tools/ai-sim`, labeled as simulated. `--note hole-up="..."` shows a line with that play's runs, for example how the test differs from the play.

The loop: change the play or the plugin, record a session, run `overlay.py`, look at the biggest difference. Tests: `python -m pytest test_overlay.py`.

## What it can't show

- What an enemy aims at. `shoot-and-hide` knows who fires, not at what.
- Real gunfire by the player: a gunshot is only its noise, so nobody is hit.
- The player is placed and slid along, without footsteps, sneaking or input. How enemies react to the way someone really moves still needs a person.
- The player can't die and has no gear.
- Whether it is fun, or looks and sounds right.

## Add a scenario

Add it to `SCENARIOS` in `scenarios.py` with its steps and checks. Then add made-up recordings to `test_ai_tests.py`, one that must pass and one that must fail, and run `python -m pytest test_ai_tests.py`. The tests also check that the player's path doesn't go through walls or cover.
