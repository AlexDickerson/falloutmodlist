# Game checks

Checks a round of the mod list in the real game, so that Alex only gets what a person has to judge. Each check answers one item of the test page and has the same name.

It starts one copy of the game through [game-slots](../game-slots), goes to the test room with a new character, runs console commands and presses real buttons through the [Console Bridge](../../f4se/plugins/console-bridge) (0.4.0 or newer), and closes the game again. It never loads or writes a save.

```
python check.py --slots "<game-slots folder>" --round round.json --out results\name
```

- `--round` is the round's file, which says what the test kit holds.
- `--only health-500,burst-three` runs some of them.
- `--prove` also breaks each thing on purpose, to see whether its check notices. Do this for every new or changed check. Until one has noticed its fault in the real game, its results don't count.

`results.json` has one entry per check, in the form the test page takes:

| State | Means |
| --- | --- |
| passed | It does what it should |
| partly | The same, but `left` says what a person still has to look at |
| failed | It doesn't. `note` has what was measured and what was expected |
| unknown | The check itself didn't work. This says nothing about the list, so don't put it on the page |

Exit code 0: all passed. 1: something failed or is unknown. 2: someone else has the PC.

After an install, `util-load` and `plugins` cover starting, crashes and the logs of our own plugins. A plugin that writes a warning or an error to its log fails the round.

## Add a check

Write a function in `checks.py` that measures one thing and returns a sentence with the numbers. Raise `Wrong` if the list is wrong and `CantTell` if the measurement didn't work. Give it a `fault`, and teach the made-up game in `test_checks.py` the same rule.
