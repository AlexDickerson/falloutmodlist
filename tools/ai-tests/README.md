# Enemy AI tests

Tests the enemy AI in the real game, without anyone playing. The [AI Tests plugin](../../f4se/plugins/ai-tests) plays each scenario in the [killhouse](../killhouse) and records every enemy, and a report says which behaviors worked. Dev only.

| Scenario | What happens | What must follow |
| --- | --- | --- |
| `quiet` | The player stands hidden in the control room | Nobody notices |
| `gunshot` | A shot in the front yard | Enemies come. The base game does this, so a failure means the test setup is wrong |
| `shout` | An unarmed spotter finds the player in a closed room | Others in the house join after the shout and before any shot; the outpost doesn't |
| `silenced` | The spotter dies before it can shout | Nobody else learns anything |
| `search` | The player is seen, runs to the control room and disappears | Enemies come in, through both doorways, and search for at least 75 seconds |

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

## Reading the result

The game's AI is partly random, so each scenario runs several times and a check passes when enough of those runs do (`share` in `scenarios.py`). A change of one run between two builds means nothing; repeat that scenario more often to be sure. `NO RESULT` means that more than half the runs didn't go as set up, for example because the spotter shouted before it was killed.

## What it can't show

- The player is placed and slid along, without footsteps, sneaking or input. How enemies react to the way someone really moves still needs a person.
- The player can't die and has no gear.
- Whether it is fun, or looks and sounds right.

## Add a scenario

Add it to `SCENARIOS` in `scenarios.py` with its steps and checks. Then add made-up recordings to `test_ai_tests.py`, one that must pass and one that must fail, and run `python -m pytest test_ai_tests.py`. The tests also check that the player's path doesn't go through walls or cover.
