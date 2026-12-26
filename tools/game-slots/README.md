# Game slots

Lets several threads test in the real game on one PC without getting in each other's way. Dev only.

There are four slots, each for one copy of the game. All copies use the same installed mod list and the same Mod Organizer profile (`AI Tests`). To test other files, claim the whole PC and swap them.

```
python game.py status
python game.py claim --as "Fix the reload" --for "shout test" --slots 2 --wait 15
python game.py run 3fa91c --plan plans --out results\0.3.2
python game.py release 3fa91c
```

`run` plays plans from [ai-tests](../ai-tests) and collects traces, logs and frame rates in the layout that `report.py` and `frames.py` read. `--plan` is one file, or a folder with `plan-1.txt`, `plan-2.txt` and so on.

For anything else, use the console:

```
python game.py start 3fa91c --visit DebugRange
python game.py send 3fa91c "player.getav health" "player.additem f 10"
python game.py stop 3fa91c --out results\health
```

The exit code says whether a command ran, not whether the game accepted it, so read the text. It needs AITestRunner 0.4.1 and Console Bridge 0.3.1. The character is a default one with no gear. `--copy 2` talks to the second copy of the claim.

## Rules it keeps

- Exit code 2 means not now: slots are taken, or the game, Mod Organizer or Wabbajack was opened by someone else. `--wait` keeps trying. Slots go to waiting claims in order, so a claim that needs several isn't passed by smaller ones.
- A slot lasts 20 minutes unless `--minutes` says otherwise, at most 45. `renew` extends it, and `run` does so by itself. When a claim runs out or is released, its games are ended.
- To withdraw a call that still waits, `release` its claim, which `status` lists. Don't end the program: if it holds the tool's lock at that moment, Windows can take minutes to free it, and every other call has to wait.
- `claim --pc` is for installs, DLL swaps and compiles. While it waits, no new slots are given out, and `check.py` and `pictures.py` give theirs back after the current step. A long run of your own should ask `Slots.pc_wanted()` between its steps and do the same. It doesn't run out by itself, because the mod list may be half changed: `status` shows it as overdue until someone checks and releases it.
- If an install changed the played profile but not the test profile, no test starts until that is put right. `release --synced` says that nothing was needed.
- It never ends a game it didn't start. If one is opened by hand next to the tests, the tests end.
- **For Alex:** `Stop game tests.cmd` ends all tests and keeps new ones away for 10 minutes. Use it before playing if a test is running: Mod Organizer runs only once, so the game would otherwise start with the test profile.
- Each `run` writes `installed.json`, with the MD5 of every plugin and DLL in the profile, and prints a short version of it. Compare two results only if these are equal.

## The view for Alex

`watch.py` shows what each copy is testing and how far it is, who waits, and what finished. `python watch.py` prints it once. With `--issue owner/repo/number` it keeps the text of that GitHub issue current through the `gh` that is signed in, so it can be read on a phone. The issue must be in a private repo.

- It only reads, and never takes the lock. It writes `watch.json` (what it saw and what finished) and `watch.log` (errors) next to `state.json`.
- The title and purpose are what a thread gave with `--as` and `--for`, so write them for a person.
- Plans show their run from the copy's recording. `check.py` writes the check it is at to `steps/<claim>.json`. Games that the holder of the whole PC starts past this tool show only if they record a plan.
- It doesn't know the order of the next installs, and it can't judge a plan: "played all 4 runs" says nothing about what the runs showed.

## How it works

Mod Organizer runs only once and gives its files only to programs that it started. So the first test starts it with a small host, `game.py host`, and the host starts copies for every thread, one at a time. It closes after a minute without work, and Mod Organizer's selected profile is put back.

Claims are in `state.json`, next to the script or in the folder that `--state` names. `config.json` in that folder needs `manager` (ModOrganizer.exe), `loader` (f4se_loader.exe) and `logs` (the F4SE log folder). If `python` comes from the Microsoft Store it also needs `python`, the path of another Python's pythonw.exe. It can change the values at the top of `game.py`.

Mod Organizer can't start anything from inside a Windows job that keeps its programs in, and some terminals and Pythons are in one. With `"outside_job": true` Windows' management service starts it instead, so any terminal works. Alex allowed that for this tool. Without it, the tool refuses to start where it notices such a job, but misses some (PowerShell with python.org's Python).

`python -m pytest` tests it without Windows or the game.
