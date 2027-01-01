# Game checks

Checks a round of the mod list in the real game, so that Alex only gets what a person has to judge. Each check answers one item of the test page and has the same name.

It starts one copy of the game through [game-slots](../game-slots), goes to the test room with a new character, runs console commands and presses real buttons through the [Console Bridge](../../f4se/plugins/console-bridge) (0.4.3 or newer), and closes the game again. It writes two saves per slot, `GameBase1`, `GameCheck1` and so on, into the test profile's own folder, and loads nothing else.

```
python check.py --as "<thread title>" --slots "<game-slots folder>" --round round.json --out results\name
```

On Alex's PC, `python` is the one from the Microsoft Store, 3.12.

- `--round` is the round's file, which says what the test kit holds.
- `--only health-500,burst-three` runs some of them.
- `--file my_checks.py` adds the checks in a file of your own, see below. Without `--only`, it runs those, `util-load` and `plugins`. Give it several times to test changes of several threads in one go, and add `--full` for the usual checks as well.
- `--list changes.json` runs the checks on [a mod list of your own](../game-slots/README.md#a-list-of-your-own), so a build can be checked before it is installed. `--no-ui` leaves out PrismaUI; use it for your own checks unless they are about our panels.
- `--for "Full check of the 6:24 PM install"` says in the test view what the run is for. Left out, it reads "Full check of the mod list (44 game checks)", or for part of them "3 game checks: health, stats".
- `--copies 4` shares the checks between up to four copies of the game, see below.
- `--wait 120` is how many minutes it queues for a free copy of the game before it gives up with exit code 2. 120 is the default.
- `--prove` also breaks each thing on purpose, to see whether its check notices. Do this for every new or changed check. Until one has noticed its fault in the real game, its results don't count.

- `--fresh` always starts a new game and closes it afterwards, see the next section.

`results.json` has one entry per check, in the form the test page takes:

| State | Means |
| --- | --- |
| passed | It does what it should |
| partly | The same, but `left` says what a person still has to look at |
| failed | It doesn't. `note` has what was measured and what was expected |
| skipped | Dedicated setup required. No assertion ran. |
| unknown | The check itself didn't work. This says nothing about the list, so don't put it on the page |

Exit code 0 allows partial results and planned skips. 1: something failed. 2: someone else has the PC. 3: nothing failed, but a check said unknown or didn't notice its fault.

After an install, `util-load` and `plugins` cover starting, crashes and the logs of our own plugins. A plugin that writes a warning or an error to its log fails the round.

If a game stops in the middle of a run, the run starts a new one in the same copy and goes on, twice at most. `util-load` still fails and names the check, so the crash counts. A check during which the game stopped twice is `unknown`.

## One game for several runs

Starting a game takes about 40 seconds and making its first save another 20. So a run that ended well leaves its game open for three minutes, and the next run on the same build and list goes on in it. The slot counts as free meanwhile, so nobody waits for it.

Taking over a game loads its first save (`GameBase1`) and compares health, AP, carry weight, stats, gun, menus and the dead with what they were then. If anything differs, a new game starts. `game.log()` and `game.hits()` leave out what the runs before made the plugins write. `util-load` and `plugins` keep their result from the start of that game, and the note says so. What fails in a used game runs again in a new one, and only that counts; `in_a_used_game` keeps the first result.

Loading a save doesn't undo everything: not `setgs`, not switches such as `tcai`, not MCM settings, and not what a plugin keeps in memory. That could also make a check pass wrongly, which no second run would catch. So a game is shared only if every check of a run is marked `again=True`. Copies inside Mod Organizer, `--round`, `--full`, `--prove` and `--copies` always get new games.

To mark a check, find out first whether it is safe:

1. `--fresh`, then twice with `--reuse-anyway`, together with other checks that use the same plugins, in another order or selection. States and numbers have to be the same.
2. `--reuse-anyway --prove` right after such a run: it still has to notice its fault in the used game.

## Install rounds

The installer passes the round, isolated list, copies and extra files to this runner.
Use `sh full-check.sh <game-checks folder> <new output folder>` after releasing the install claim.
The wrapper supplies `--full` only when there are no extra arguments. With other flags, include
`--full` or specify a level with the round. `--only` always wins for a targeted rerun.

| Append to the installer command | Coverage |
| --- | --- |
| Nothing, or `--full --level routine` | Two R trials per gun on unrelated installs |
| `--full --level deep` | Full timing sweep for guns, ammo, magazines, animation, input, stats, engine, load order or uncertain changes |
| `--full --level release` | Full sweep and cell timing. Also run both isolated setups below for a release candidate |
| `--only area-cells-time --fresh` | Dedicated performance comparison for loader, world and engine changes, and periodic measurements under comparable load |
| `--only reload-key-m4,reload-key-mp5,reload-key-laser --fresh` | Full diagnostic sweep. Append `--level routine` to repeat just the sample |

A standalone `--file extra/reload_key.py` also defaults to deep. The sample presses R 0.1 s after hip fire at
Agility 1 and 6 s after aimed fire at 10. Each must fire and start reloading within one second of R.
Other delays, the opposite stance at each speed and empty automatics can expose failures the sample misses.
Deep and release use all six delays at both speeds and stances, plus six empty trials for each automatic
(30 M4A1, 30 MP5, 24 laser). The one-spare, rig and other reload tests stay separate.
The aggregate records the level. An incomplete shot is unknown and a missed, late or wrongly refused reload fails.
Cell list, standard loader, save and animation stress checks remain in every full round.

Two IDs are shown as skipped until tested separately. On relevant changes and before release, run
`python check.py` with the usual claim and output arguments, a fresh isolated list and one of these selections.

- `--file extra/five_fixes.py --only bullet-time-toggle --list toggle.json --fresh` needs exactly one added or replacement folder with `MCM/Settings/BulletTime.ini`, section `[Controls]`, `bToggle=1`, `iKey=3`. Supervise the PC and keep the claimed game in front. It checks the foreground window before each real G.
- `--file extra/interactions.py --only interactions-sexchange --list quick.json --fresh` needs the Quick Start quest and a compatible Console Bridge, as described in that file.

A missing targeted prerequisite is an error or unknown. Keep the separate build IDs with those results.
Do not count the visual lever inspection as automated. The MP5 mode-set and ordered-transition checks
can run on different copies or alone, so both still equip the weapon independently.

## Several copies

Example with a selection of extra files:

```
python check.py --as "<thread title>" --slots "<game-slots folder>" --round round.json --out results\name --file extra/parts_and_reloads.py --file extra/reload_key.py --file extra/ak_magazines.py --file extra/installed.py --full --copies 4
```

- Each copy has its own claim and starts as soon as its slot is free. Every copy takes the next check that nobody has, so it also works with fewer slots. One that is still waiting when nothing is left gives up.
- `survival-needs` runs with the installer's isolated list. Without a private list it is omitted because it writes the difficulty.
- `util-load` and `plugins` run in every copy, and the worst result counts. Everything else runs once.
- The results end up in one `results.json`. Each copy's logs are in `copy-1` and so on. A failure says which copy it was.
- The longest checks go first, by the times of the last run. They are kept in `seconds.json` in the game-slots folder.
- The installer includes `extra/reload_key.py`, `extra/power_armor_guns.py` and `extra/rig.py`. Run `extra/power_armor_reloads.py` and `extra/gear_range.py` separately for relevant changes.
- Also kept out: `extra/bench_long.py` (about 20 minutes; run it after a change to the weapon bench) and `extra/pipboy_music.py` (two runs with different settings and a save carried between them; run both after a change to the music stations in Engine Fixes, as its docstring says).
- If a copy crashes, that counts as a failed `util-load`, its current check says unknown, and the other copies do the rest.
- If someone waits for the whole PC, each copy finishes its current check, closes its game and queues again for the rest. What ran so far is in `so-far.json`. If the build is another one afterwards, each result still says which build it ran on, and the last lines name the older ones. This also holds for a run in one copy and for `pictures.py`.
- A few checks take one copy. More would only be starting games, which takes over a minute each.

`@check` takes four more settings for this:

| Setting | For a check that |
| --- | --- |
| `group="kit"` | depends on another one. Those of a group run in one game, in their order, without a break for an install |
| `last=True` | changes the game so much that it has to come after the others |
| `alone=True` | changes something that all copies share, such as a setting in MCM. It waits until no other copy of the same run plays. Copies of other runs aren't held back |
| `fresh=True` | needs the game as it started, before the save is loaded |

## Copies on the server

For a synced install round, the operator can append `--full --level routine --server 4 --server-base`
to the four-copy installer command when the queue allows four server copies. Respect the applicable
slot limit. Each worker claims one slot. The same options work with deep and release.
Use this only after confirming that the PC overlay has no changes affecting the shared tests.
Otherwise keep the round on the PC. A stale server cannot run checks against the new build.

`--server-base` keeps the entire installer list on the PC. Server workers use the synced base,
taking reviewed groups from the same queue. PC-only groups, kit, UI, file and isolated setup
checks stay local. Startup checks still run on each copy and the worst outcome counts.
Work is shared as slots become available, without fixed quotas. Keep both IDs for build reporting.

For other lists safe to share, `--server 3` adds up to three copies on the [Linux server](../game-slots/SERVER.md) to `--copies`, so the PC needs fewer:

```
python check.py ... --full --copies 1 --server 3
```

- They take the checks that don't need the PC. A check says that it does with `@check(..., pc=True)`, a whole file with `PC_ONLY = True`: our panels, window keys, pictures and the game's memory.
- A server copy plays the installed list without PrismaUI and without "(personal)" mods. Each of its results says `"on": "server"`, and its note "(server copy, without PrismaUI)".
- The server must hold the installed version (`game.py server-sync`). If it doesn't, or can't be reached, the PC copies do everything.
- A check that fails or can't be measured on the server runs again on the PC. The PC result counts for individual checks. Startup failures still count across all copies. The server's one is kept under `on_server`, and the run names what differed.
- `--copies 0 --server 3` runs on the server only and leaves out what needs the PC. Use it to compare with a run on the PC. Not with `--round`: there, `util-load` and `plugins` have to run on the PC.
- For an install, a server copy closes its game after the current check and queues again.
- While Alex plays, `--copies 0 --server 3` goes on: a claim made with `game.py claim --pc --playing` doesn't hold server copies up. For a PC claim made before that option existed, `--not-installing` says that its holder installs nothing; ask them first.

## Add a check

A thread that tests its own feature puts its checks in a file of its own and passes it with `--file`. [extra](extra) has such files. A check for every round goes into `checks.py`.

```python
from checks import M4, RIFLE_AMMO, Wrong, check, stat


@check("my-luck", fault=stat("luck", 1))
def luck(game, kit):
    found = game.number("player.getav luck")            # the number after the last >>
    if found != 1:
        raise Wrong(f"Luck is {found:g} in a new game, but should be 1.")
    return "Luck is 1 in a new game."


@check("my-shot", fault=stat("actionpoints", 0))        # a fault that changes nothing: --prove will say so
def shot(game, kit):
    game.hold(game.form(*M4), game.form(*RIFLE_AMMO), 90)       # in hand, loaded and drawn
    if (fired := game.shots(0.1)) < 1:                          # holds the trigger for 0.1 s
        raise Wrong("The M4A1 doesn't fire.")
    return f"A tap fires {fired} rounds."
```

`game.run(...)` sends any console command or `!` command and returns what was printed, `game.state()` is the player's state and `game.log("SelectFire")` a plugin's log.

A check is a function that measures one thing and returns a sentence with the numbers. Raise `Wrong` if the list is wrong and `CantTell` if the measurement didn't work. Give it a `fault`, and teach the made-up game in `test_checks.py` the same rule.

## Pictures

For what a person has to judge, such as where a gun sits in the view, `pictures.py` takes pictures from a copy of the game:

```
python pictures.py --as "<thread title>" --slots "<game-slots folder>" --series series.json --out pictures\name
```

```json
[
 {"item": "pos-forward", "subject": "M1 Garand", "gun": ["M1Garand.esp", "000F99"], "parts": [["M1Garand.esp", "000849"]], "poses": ["hip", "aimed"]},
 {"item": "fp-armor-arms", "subject": "Metal armor", "gun": ["mwiim4.esp", "000001"], "wear": [["IronManOutfits.esp", "0008D8"]]},
 {"item": "preview-face-2", "subject": "Classic Metal Helmet", "preview": ["f3metalarmor.esp", "000F9A"]}
]
```

- It takes the window of the copy that this call started, never the screen or another window, and doesn't bring it to the front. It needs Pillow, which the Python from the Microsoft Store has on Alex's PC.
- All pictures of guns are taken at the same spot, at noon under a clear sky, looking up at it. The files are called `<item>--<subject>--<pose>.jpg`, and `notes.txt` says for each what was in hand, with its attachments.
- `hip` is half a second after the aim key is let go, because the game lowers the gun about 3 s later, `ease` a few seconds without a key, when many guns are lowered or raised, and `aimed` is with the sights up. `reloaded` is aimed too, after one shot and a reload, and `emptied` after the reload of an empty gun. `reload` gives eight pictures from a reload in slow motion, `reload_empty` the same for an empty gun, `fire` six from the moment of a shot, `empty` one after the last round, and `side` one from the side, in the hands of a raider. `side` has to be the last pose, because the gun is given away for it. `preview` shows an item as a container does.
- `--list changes.json` takes them with [a mod list of your own](../game-slots/README.md#a-list-of-your-own), so a build can be judged before it is installed.
- `parts` are fitted first. Without them, a gun has the random attachments it comes with. `without` names attachments it must not come with, such as a scope that no other part replaces. `wear` goes over the Vault 111 Jumpsuit.
- Exit code 0: all pictures are there. 2: someone else has the PC. 3: some are missing, and `notes.txt` says why.

## Picture queue

A thread that only wants to see something needs no copy of the game. It leaves a request and carries on:

```
python picture_queue.py add --as "<thread title>" --series series.json
python picture_queue.py status <request>
```

The tool is installed in `Stream Work\_slots\pictures\tools\game-checks`, where it needs no `--slots`. `add`, `status` and `withdraw` only touch files, so they also work through folder access, without a session on the PC:

```
python3 "$HOME/mnt/Stream Work/_slots/pictures/tools/game-checks/picture_queue.py" status
```

- The series is the one of `pictures.py`, see above, plus `screen`, see below. The pictures get to `_slots\pictures\asked\<request>`, with `notes.txt`: the build and the gun's real parts for each. Name every part that matters, because the others are random.
- **Who takes them:** when a copy of `check.py` or `pictures.py` is done, it hands its running game to the queue instead of closing it. Results and logs are finished before that. The pictures are taken by the installed copy of the queue, not by the one in your clone. If nobody hands one over, `picture_queue.py serve` queues for a copy like everyone else. `add` starts it by itself on the PC. Through folder access it can't, and says so. If the PC is idle then, open a session on the PC in `Stream Work` and run `serve` there.
- At most one copy takes pictures at any time. It gives way to an install after the current entry, and after five minutes to anyone who waits for a copy.
- Each request gets one entry in turn, so a long series doesn't hold up a single picture.
- `--build 1a2b3c4d` waits for that build, and `--not-build 1a2b3c4d` for the next one after it. Every result names its build, and `status` warns if a request has pictures from two.
- An entry gets two tries, each in another game. Exit code of `status <request>`: 0 all there, 2 not finished, 3 finished, but some are missing and `status` says why.
- Nobody is told when a request is done, so look again later.
- Lines that start with `!!!` in `status` or `add` mean that no pictures are being taken: the queue failed, or a request has waited for over an hour. The usual cause is an installed copy that is older than main.

`lineup` is for many looks of worn things, such as every paint of a helmet. Up to 8 wearers are dressed out of sight and then step in front of the camera in turn, which takes about a third of the time per picture of one entry each.

```json
[
 {"item": "helmets", "subject": "Recon paints", "frame": "head", "views": ["front", "side"], "lineup": [
  {"subject": "plain", "wear": [["IronManSuits.esp", "000801"]]},
  {"subject": "officer", "wear": [["IronManSuits.esp", "000801"]], "parts": [["IronManSuits.esp", "000900"]]}
 ]}
]
```

`wear` goes over the jumpsuit, and `parts` go on its first item. `views` are `front`, `side` and `back`, `front` if left out. `frame` is `head` or `body`, `body` if left out. The files are called `<item>--<subject>--<wearer>-<view>.jpg`. More than 8 looks go in more entries.

`screen` is for anything that isn't a gun or a preview, such as a menu or a place. It takes one picture after these commands:

```json
[
 {"item": "panel", "subject": "Inventory", "screen": ["player.additem {mwiim4.esp:000001} 1", "!press Pipboy", "!wait 3"], "opens": true},
 {"item": "place", "subject": "Red Rocket", "visit": "RedRocketExt", "screen": ["tm", "!wait 1"], "after": ["tm"]}
]
```

`{plugin.esp:000001}` stands for a form. Once one of our own panels is open, `!key 72` presses a key in it, here H, by its Windows number; `!press` only reaches the game. `opens` makes sure that the picture shows a menu: the name of one, such as `ContainerMenu`, or `true` for anything that pauses the game, such as our own panels. Without it, a menu that didn't open gives a picture of the room. It starts at the usual spot, at noon, looking straight ahead, and loads the start save afterwards. That doesn't undo switches such as `tm`, so they have to be switched back in `after`. Don't change settings in MCM: all copies and the played profile share them.

## Good to know

- **Several `check.py` can run at the same time**, each in its own slot. Every plugin that the checks read logs per copy since December 25, 2026. If yours still logs to the shared folder, run it alone.
- A menu that a check leaves open is closed. If it stays, the rest of the run goes to a new game, at most twice.
- Lineups are taken in the empty picture room (`coc IronManPictureRoom`) if the game has `GearTestStudio.esp`, so nobody has to be disabled first.
- To test another DLL, claim the whole PC, swap it, release, then run the checks.
- `--out` must be a new folder. Without `--round`, the checks of the test kit say unknown.
- The checks of a copy share one game, and what one leaves behind stays: after `health-level` the character is level 30, and what is in the inventory stays there. Put back what you change, for example with `with game.stats("strength"):`.
- The character starts with Agility, Intelligence and Endurance at 5, because reload speed and action points depend on them. A check that wants other values sets them itself.
- Before each check, the player goes to a clear spot, in first person and facing a wall three meters away. `game.ready(OPEN)` faces 25 m of open floor instead. Next to a workbench, the key that draws a gun uses the workbench.
- In third person, shots go past a target that is close, and the gun stays in a ready pose (state 5) for about five seconds after a shot. `game.view("Third")` switches to it.
- All checks with `--prove` take about 25 minutes in one copy.
- After `tina-barrels-2`, shots go anywhere for the rest of that game, although the player looks at the target. Neither `game.reload()` nor `game.back()` puts that right, so `check.py` runs it last. The cause isn't known. The Whalegun's barrels do no harm, and two minutes of play with Tina's gun and 12 fitted barrels didn't either.
- After about a minute without a key, the game's idle camera takes over. `game.run()` presses an unused key now and then to prevent that.
- The game's own Pip-Boy closes with neither `!press` nor a key sent to the window. `rig.real_key(game, 0x0F)` sends a real Tab, and brings the game's window to the front for it.
- A new gun brings a few loose rounds. `game.hold` sets the ammo after that.
- Getting some items, such as the HK G11, opens a view of it on the whole screen and pauses the game. `game.ready()` closes it.
- In god mode the hit log says 0 health damage.
- The console doesn't call it an error if it doesn't know a stat. It prints `Item '...' not found`, and nothing happens. So a fault can do nothing at all, which `--prove` shows.
- The way the game is started tells plugins nothing about a new game. `check.py` saves and loads once, so that they hear of a loaded one. A check with `fresh=True` runs before that.
