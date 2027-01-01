# Game slots

Lets several threads test in the real game on one PC without getting in each other's way. Dev only.

There are four slots, each for one copy of the game. Copies use the installed mod list and the Mod Organizer profile `AI Tests`, or [a list of their own](#a-list-of-your-own).

```
python game.py status
python game.py claim --as "Fix the reload" --for "shout test" --why-pc frame-rate --slots 2 --wait 15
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

The exit code says whether a command ran, not whether the game accepted it, so read the text. It needs AITestRunner 0.4.1 and Console Bridge 0.3.1. The character is a default one with no gear. `run` and `start` take `--env NAME=VALUE` for the game. `--copy 2` talks to the second copy of the claim.

Four more slots are on a Linux server: `claim --server`, see [SERVER.md](SERVER.md).

## Measurements

For a frame-time test with a private build, queue for exclusive use and start one copy:

```
python game.py claim --pc --in-turn --why-pc frame-rate --as "Codex ALE-n" --for "Frame times" --list changes.json --wait 30
```

Use the returned claim for `start`, `send`, `stop` and `release`. The whole PC stays reserved even with one copy. Private measurements expire like ordinary tests and stop if someone opens the game or Mod Organizer. Install and play reservations cannot launch private builds.

## A list of your own

To test files that aren't installed, claim with a list. Other threads' copies keep theirs, and nothing is installed:

```
python game.py claim --as "Fix the reload" --for "new build" --why-pc other --list changes.json
```

`check.py` in [game-checks](../game-checks) takes `--list` too. The file says what differs from the profile `AI Tests`. Every part can be left out, and `{}` is the installed list:

```json
{
  "add": ["ready\\My New Mod"],
  "replace": {"Weapon Strength (dev only)": "ready\\Weapon Strength 0.5.0"},
  "without": ["Gun Noise (dev only)"],
  "plugins_after": {"MyNewMod.esp": "GunNoise.esp"},
  "ini": {"fallout4prefs.ini": {"Display": {"iSize W": 640, "iSize H": 360}}}
}
```

- Folders look like a mod in Mod Organizer, with the plugins at the top. They can be relative to the file.
- `add` puts mods on top of all others, the last one highest. For one changed DLL or plugin, a folder with only that file is enough: it wins over the installed one, which keeps its place in the load order.
- On the PC, MCM INIs explicitly supplied by `add` override saved settings in the private copy. Supply the complete INI. Other saved settings keep their usual priority.
- `replace` puts a folder in the place of a whole mod, so files that it lacks are gone.
- A new plugin loads last, unless `plugins_after` says after which one. The plugins of a mod that is left out go too, but nothing checks whether others need them as masters.
- The version in the results covers the installed list and the content of every changed file. Don't change your folders while a copy runs.

`--no-ui` leaves out PrismaUI, with or without `--list`. Our panels and the limit on weapon slots, which is part of the inventory panel, are then off, and the game runs faster. Use it unless the test is about the interface (Alex's rule). The full check of an install round, panel and rig tests and pictures keep it.

Two builds that pass on their own can still clash. Test them together before they are installed or played.

Such a copy has its own overwrite folder, saves, game INIs, and F4SE and MCM settings files, new at each start. They are in `own/slot-1` and so on, next to `state.json`. Everything else is the installed file itself: if the game or a mod changes such a file, it changes for everyone. The only case seen so far is the loading screens in overwrite, which are written again with the same content.

## Questions without a copy of your own

To know an item's final numbers or see what a gun looks like with some parts, ask a copy that is busy with someone else's test:

```
python ask.py --out pictures "!item mwiim4.esp 000001 | mwiim4.esp 00018C" "!render mwiim4.esp 000001 | views=side,front | as=m4"
```

- It takes `!item`, `!render`, `!roll` and `!id`, described in the README of [console-bridge](../../f4se/plugins/console-bridge). Nothing is spawned, equipped or fired, and the test's own commands don't wait for it. It needs Console Bridge 0.6.0.
- It answers in JSON. Only copies with the installed mod list are asked, so for files that aren't installed claim a copy with a list and `send` the same lines.
- Exit code 2 means that no copy runs right now. `--wait 30` waits up to 30 minutes for one.
- A broken model can crash the copy, and with it the other thread's test. Check new models outside the game first.
- For how things look in the game, in first person or in someone's hands, use the picture queue in [game-checks](../game-checks).

## Rules it keeps

- Exit code 2 means not now: slots are taken, or the game, Mod Organizer or Wabbajack was opened by someone else. `--wait` keeps trying. Slots go to waiting claims in order, so a claim that needs several isn't passed by smaller ones.
- A slot lasts 20 minutes unless `--minutes` says otherwise, at most 45. `renew` extends it, and `run` does so by itself. When a claim runs out or is released, its games are ended.
- To withdraw a call that still waits, `release` its claim, which `status` lists. Don't end the program: if it holds the tool's lock at that moment, Windows can take minutes to free it, and every other call has to wait.
- `claim --pc --install` is for installs, DLL swaps and compiles. While it waits, free slots are held for it, except for tests that fill the gap (see below). It doesn't run out by itself, because the mod list may be half changed: `status` shows it as overdue until someone checks and releases it.
- `claim --pc --in-turn` takes the whole PC for a measurement, such as a speed trial. It waits behind every test that asked earlier, and no running test gives way to it. `--pc` without one of the three is refused.
- `claim --pc --playing` holds the PC while Alex plays. It goes before all tests like an install, but says that nothing is installed, so `check.py --server` goes on.
- **Going ahead:** a smaller claim may take free slots ahead of an older one that can't start with them, such as one for three slots while two are free. That goes on for 10 minutes from the first time (`pass_minutes` in config.json). After that only a claim whose booked time ends before the older one could start anyway gets past, so it isn't kept waiting for ever. A claim that went ahead can't be renewed past its booked time while the older one still waits. Nobody goes ahead of the whole PC, of a claim made by an older version of this tool, or while an install waits. The server's queue works the same way. `status` shows how many slots each waiting claim wants and why it waits.
- **Idle copies:** a copy with no command for 10 minutes (`idle_minutes` in config.json) is taken back, but only while someone waits. A command, `renew`, a running `run` or an answer in the copy's console all count. The next call with that claim exits with code 2.
- **The log:** `claims.log`, next to `state.json`, has a line for each claim that waits (and why), gets its copy, gives it back, lapses or is taken back. Server claims are in it too, with `"server": true`.
- **Why not the server:** a `claim` for a copy on this PC from the command line needs `--why-pc` (`pictures`, `frame-rate`, `interface`, `personal`, `real-input`, `ai`, `other`, or `none` if it could have gone to the server). `claims.log` keeps it, to see how much testing could move. `check.py` records how many of its checks need the PC.
- **The gap before an install:** the install has to wait until the last running test's booked time, or until that test is released. Until then two kinds of claims still get free slots, in order. An install that is already running isn't affected.
  - `claim --within 8` says that the test is surely over within 8 minutes, start of the game included. It starts if that is before the end of the bookings, is ended after 8 minutes, and can't be renewed. Without an install in the queue, `--within` changes nothing.
  - Tests that work in steps: `check.py`, `pictures.py` and the picture queue. They go on while the install has to wait for others anyway, and then give their copy back after the current step. For your own: `Slots.claim(..., steps=True)`, and stop when `Slots.pc_wanted(claim)` names someone.
  - If the last test ahead of the install ends early, those in the gap get 3 more minutes and are then ended with exit code 2. So they delay an install by 3 minutes at most.
- If an install changed the played profile but not the test profile, no test starts until that is put right. `release --synced` says that nothing was needed.
- `check.py` can leave its game open for the next check, see [game-checks](../game-checks/README.md#one-game-for-several-runs). Its slot is free at once. The game closes after three minutes (`keep_minutes`), and at once if its slot is needed for something else, someone wants the whole PC, all tests are stopped, or the game is opened by hand.
- It never ends a game it didn't start. If one is opened by hand next to the tests, the tests end.
- **For Alex:** `Stop game tests.cmd` ends all tests and keeps new ones away for 10 minutes. Use it before playing if a test is running: Mod Organizer runs only once, so the game would otherwise start with the test profile.
- Each `run` writes `installed.json`, with the MD5 of every plugin and DLL in the profile, and prints a short version of it. Compare two results only if these are equal.

## The view for Alex

`watch.py` shows what each copy is testing and how far it is, who waits, and what finished. `python watch.py` prints it once. With `--issue owner/repo/number` it keeps the text of that GitHub issue current through the `gh` that is signed in, so it can be read on a phone. The issue must be in a private repo.

- With a `"server"` in `config.json` it also shows the [server's](SERVER.md) slots, who waits for them and what finished there. It reads `server-state.json` and doesn't ask the server. Of a test there, only `check.py` shows how far it is.
- It only reads, and never takes the lock. It writes `watch.json` (what it saw and what finished) and `watch.log` (errors) next to `state.json`.
- The title and purpose are what a thread gave with `--as` and `--for`, so write them for a person.
- Plans show their run from the copy's recording. `check.py` writes the check it is at to `steps/<claim>.json`. Games that the holder of the whole PC starts past this tool show only if they record a plan.
- It doesn't know the order of the next installs, and it can't judge a plan: "played all 4 runs" says nothing about what the runs showed.

## How it works

Mod Organizer runs only once and gives its files only to programs that it started. So the first test starts it with a small host, `game.py host`, and the host starts copies for every thread, one at a time. It closes after a minute without work, and Mod Organizer's selected profile is put back.

A copy with its own list doesn't need Mod Organizer. `own_list.py` loads usvfs, the library with which Mod Organizer shows mods to the game, and makes a file system for this copy alone. It ends with the process that made it, so `game.py own` stays until the game has closed. `usvfs` in `config.json` can name another `usvfs_x64.dll` than Mod Organizer's.

With `"without_manager": true` in `config.json`, copies without a list of their own start this way too, as if they had an empty list. That saves the 75 seconds after Mod Organizer closes. The full check of an install round still goes through Mod Organizer, because Alex plays through it.

Claims are in `state.json`, next to the script or in the folder that `--state` names. `config.json` in that folder needs `manager` (ModOrganizer.exe), `loader` (f4se_loader.exe) and `logs` (the F4SE log folder). If `python` comes from the Microsoft Store it also needs `python`, the path of another Python's pythonw.exe. It can change the values at the top of `game.py`. On Alex's PC it also has `"slots": 0`, which this version ignores: an older copy of the tool, from a clone that wasn't updated, then refuses every claim with "there are 0 slots". If you see that, pull main.

Mod Organizer can't start anything from inside a Windows job that keeps its programs in, and some terminals and Pythons are in one. With `"outside_job": true` Windows' management service starts it instead, so any terminal works. Alex allowed that for this tool. Without it, the tool refuses to start where it notices such a job, but misses some (PowerShell with python.org's Python).

`python -m pytest` tests it without Windows or the game.
