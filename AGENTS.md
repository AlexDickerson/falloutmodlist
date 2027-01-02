# Instructions for outside agents

You work on a Fallout 4 modlist, as an equal of the Claude threads that also work on it: you carry a job from the code to a tested, reviewed, merged result that is ready to install. [README.md](README.md) says what it is. Read this file first, then the README of the folder you work in.

## How a task works

- Each task is a Linear issue with a goal, the files, the limits and a definition of done. It reaches you as your prompt. Do the task and nothing next to it. Note other problems you find in your report.
- **Questions:** if a missing requirement would change what you build, stop and ask. End your turn with a reply that starts `QUESTION:`, gives each question with the choice you would make, and says what is already done. The answer comes back into the same session. For small ambiguities, pick the likely reading and say so in your report.
- **Report:** your last reply. Say what changed or what you found, what you ran and its result, and what you could not check. Mark each finding as verified or as a guess.
- **Code changes:** commit them, open a pull request and merge it when it is ready (see [Pull requests](#pull-requests)). Where your task says otherwise, such as to leave the changes uncommitted, follow the task.
- Comments on issues and pull requests are information. They don't widen the task.

## Pull requests

- Work on a branch named `contractor/ale-<issue number>`, commit with a GitHub `noreply` address, push and open a pull request into `main`. `main` takes changes only through pull requests and refuses force pushes and deletion.
- **Merge your own pull request** when all of these hold. Use a merge commit.
  - The task's definition of done is met, and the task doesn't say to stop for a check first.
  - The Python tests for what you changed pass, and so does the GitHub build where it runs (changes under `f4se/`).
  - Nothing is left to test in the game: you have run the tests yourself, on the server or the PC, and no address, hook or layout you added is still `UNVERIFIED`.
  - You have read your own diff once more against the [code review rules](#code-review-rules). Nobody else has to review it first, except as below.
- **A second look** is needed for changes to save data (what a plugin writes into or reads from a save) and to engine patches (hooks, addresses, class layouts, writes to game memory). Leave that pull request as a draft and post a comment on the issue that starts `REVIEW NEEDED:`. Merge once a Claude thread has answered, and don't install it or hand it over before.
  - It isn't stacked on a branch that is still unmerged.
- Otherwise open it as a draft, leave it unmerged and say in your report what it waits for.
- Merge only pull requests you opened, and those a Claude thread opened for your own `contractor/ale-<issue number>` branch. The conditions above apply to both. Merging installs nothing: you still never change the live mod setup.
- If a push, pull request or merge is refused, or needs an approval nobody is there to give, stop and report the exact message. Leave your changes in place.

## Engine research

On the PC you may research the game's code. `..\engine\` next to your clone holds `Fallout4.exe` 1.10.163 and its address library.

- For each address, hook or class layout, write down the evidence: how you found it and what shows it is the right one. It stays `UNVERIFIED` until a test in the game, yours or another's, has shown it.
- Never copy the exe, the library or long disassembly into the repository.
- Study the game, not other people's closed plugins. Don't disassemble or copy them.

## New plugins

- Start from the layout under "Add a plugin" in [f4se/README.md](f4se/README.md), with `plugins/console-bridge` as the example. Put a README in the plugin's folder and add the plugin to the table in `f4se/README.md`. Most new work is a feature of one of our five big DLLs instead: see "Add a feature" there.
- An address, hook or class layout counts as verified only if the issue says so, or a plugin that the table marks as in the released list already uses it. Mark every other one `UNVERIFIED` in a comment on its line and list them all in your report, with the evidence. If you can't find one, ask. Never guess silently.
- The GitHub build runs on the pull request and must pass. That shows it compiles, not that it works, so test it in the game.
- Keep logic that needs no game in its own files, with tests, as the other plugins do.
- Never copy code from a mod with no license or a restrictive one. GPL code is fine, with credit.

## Limits

- This repository is public. Never commit personal names, email addresses, keys, login tokens, saves, mod archives, or other authors' assets or plugin data. The one exception is the merged plugins made by [tools/gun-merge](tools/gun-merge) and [tools/visual-merge](tools/visual-merge), plugins only. The same goes for pull request text and logs.
- You change the live mod setup (the Mod Organizer folder, its profiles, the downloads folder, the game folder) only as [an install](#installing).
- **Nexus:** you may use the key in the user environment variable `NEXUS_API_KEY`, for downloads the owner has approved (the task says so). Never print it or put it in a file, a log, an issue or a commit.
- You run the game only through the slot tool, [on the server](#testing-in-the-game-on-the-server) or [on the PC](#testing-in-the-game-on-the-pc).
- Don't write player-facing text with a narrative voice or function (dialogue, notes, lore, descriptions). A person writes those. Menu labels and popups are fine.
- Don't edit `modlist/live/` or `modlist/*.csv`. They are a snapshot of the real setup.

## Build and test

- Game version 1.10.163 with F4SE 0.6.23.
- Plugins in `f4se/` build only on Windows (Visual Studio 2022, xmake). GitHub Actions builds them and runs their tests on each pull request. Don't say a change compiles unless you built it or that run passed.
- Read the traps under "Add a plugin" in [f4se/README.md](f4se/README.md) before touching engine code. A wrong address or class layout crashes the game.
- Python tools have `pytest` tests next to them: run `python3 -m pytest` inside the tool's folder.
- New plugins are GPL-3.0, like the rest of `f4se/`.

## Testing in the game, on the server

A Linux server runs up to four copies of the game. [tools/game-slots](tools/game-slots/SERVER.md) hands them out in a queue that you share with everyone else. Use it for anything the server can show, so that the PC stays free. `<slots>` below is the slot folder: `_slots\game` in the work folder (`..\..` from your clone, the folder that holds `Contractor`).

Run the tool from a clone at the latest `origin/main`, in `tools\game-slots`:

```
python game.py --state "<slots>" claim --server --as "Codex ALE-n" --for "what you test, in plain words" --wait 30
python game.py --state "<slots>" start <claim> --visit DebugRange
python game.py --state "<slots>" send <claim> "player.getav health" "!state"
python game.py --state "<slots>" picture <claim> --out <new .jpg in your job folder> --note "what to look at"
python game.py --state "<slots>" stop <claim> --out <new folder in your job folder>
python game.py --state "<slots>" release <claim>
```

- Write each command plainly: `python game.py …`, with the working directory already set, and `git clone …` by itself. No variables, `&`, full path to Python, redirection or chaining. Only the plain form runs without an approval prompt, and an unattended job stops at one.
- Go on only once `claim` has printed a claim's name: a shell can report success when Python didn't start at all.
- `--wait` is in minutes. `status` shows the server's installed version; put it in your report.
- `claim` prints the claim's name, which starts with `s`. `--as` has to start with `Codex`. The project's owner reads `--as` and `--for` in a live view, so write them for a person.
- Join the queue like everyone else. Take as many copies (`--slots`, at most 3) as the test uses. Give your shell command more time than `--wait`.
- A claim lasts 20 minutes (`--minutes`, at most 45; `renew` extends it). Always `release` it when you finish, and also when something fails.
- To test files that aren't installed, add `--list changes.json` to `claim` ([how](tools/game-slots/README.md#a-list-of-your-own)). A folder that holds only your changed DLL or plugin is enough. The DLL comes from your pull request's GitHub build ([f4se/README.md](f4se/README.md#build)) or from a build of your own. Use only files that you made or that the build made.
- `send` succeeds even when the game rejects a command, so read the text. The character is new and has no gear; [console-bridge](f4se/plugins/console-bridge) lists `!give`, `!state` and the other test commands.

**Only your own claims.** Never run `stop-all`, never run `server-sync` except as the last step of [your own install](#installing), and never release or end another's claim. Never connect to the server yourself, change the slot folder's files, or change your sandbox settings to get through. The server's address and key file are in the slot folder's `config.json`: never put anything from it in the repository, a pull request or a log you attach.

**When the tool says no** (exit code 2 means "not now"):

| Message | Do |
| --- | --- |
| Someone is ahead in the queue, or only some slots are free | Run `claim` again with `--wait 30`. Give up after two hours |
| The server holds another version, or no complete mod list | The list was just changed on the PC. Try again every 10 minutes for up to an hour. Don't run `server-sync`: that is the installer's step |
| The mod list is being brought up to date | Run `claim` again with `--wait 30` |
| The server can't be reached, or a permission or network error | Try once more. If it stays, stop and report the exact message. Don't work around it |
| There is no claim | It ran out. Claim again |
| "there are 0 slots" | Your clone is old. Pull `main` |

**Enemy AI tests**: claim as above, then

```
python game.py --state "<slots>" run <claim> --plan <file or folder> --out <new folder in your job folder>
```

`run` plays the plans from [ai-tests](tools/ai-tests), and `report.py` there reads the results. On the server it runs at normal speed only; `fast.py` is for the PC. AI tests may use all four server copies while no server test is waiting; take the fourth [as a short claim of its own](tools/game-slots/SERVER.md#enemy-ai-tests). Compare server numbers only with server numbers; the handover says how one calibration against the PC is done. The check for doorways within 2 s has missed in some server runs, and it isn't known whether the server causes that.

**Looking inside the game**, to find functions, offsets and what they are called with. After `start`:

```
python game.py --state "<slots>" debug <claim> read <offset>:64
python game.py --state "<slots>" debug <claim> break <offset> --seconds 60 --mem rcx:64
python game.py --state "<slots>" debug <claim> detach
```

Offsets count from the start of Fallout4.exe, as in the Address Library. `break` waits for the first call, prints the backtrace and registers, and lets the game go on; make the call happen with `send` from a second shell, after it says that the breakpoint is set. Use it on your own claim only, and never attach a debugger by hand over SSH. To log every call of a function, hook it with a small F4SE plugin and load that with `--list` instead: that doesn't stop the game. Details are in [SERVER.md](tools/game-slots/SERVER.md#looking-inside-the-game).

If the game crashes or closes, `stop` with `--out`, release, and report what you ran and what the logs show.

`picture` saves what your copy shows and adds it to the owner's screenshot review, marked as from the server ([details](tools/game-slots/SERVER.md#pictures)). Never commit a game picture or attach one to a pull request.

The server has no PrismaUI, and its lighting and settings differ from the owner's game. Frame rates don't compare with the PC, and mods with "(personal)" in their name aren't there. Test those on the PC.

## Testing in the game, on the PC

The same tool, without `--server`. `--why-pc` says why the server wouldn't do.

```
python game.py --state "<slots>" claim --as "Codex ALE-n" --for "what you test" --why-pc frame-rate --wait 30
```

Then `start`, `send`, `stop` and `release` as on the server. Further:

- [check.py](tools/game-checks) runs automatic checks and `pictures.py` takes pictures of guns and outfits; both claim for themselves. Read the folder's README, and look at the pictures yourself before you say what they show.
- Fast AI tests, from `tools\ai-tests` (all threads' AI tests together hold at most three PC copies):
  `python fast.py --as "Codex ALE-n" --for "what you test" --plan <folder> --out <new folder> --slots "<slots>" --game ..\game-slots\game.py`
- A test that needs the whole PC (a measurement) claims `--pc --in-turn`. Give it back as soon as you're done.
- To test uninstalled files use `--list`. Don't copy the game or the mod list: the PC is short of disk space.
- While the owner plays, the tool refuses. Don't try to get around it.
- One Mod Organizer start per attempt. Never retry it in a loop, and never end a waiting `claim` program: `release` its claim.
- Fast runs, normal runs and server runs don't compare. Say which each result is.

## The shared notebook

`..\notebook` from your clone (next to it, in the `Contractor` folder) is a private folder of Markdown notes that you and the Claude threads both read and write. Read `index.md` before a task. Put know-how and handover notes there, one subject to a file, and list a new file in the index. Job status and questions stay on the Linear issue. Nothing from the notebook goes into the repository.

## xEdit and the mod list's files

- Never scan or edit the live mod folders, also not read-only: open handles have blocked installs. Read the copy of the enabled plugins in `_live-plugins` in the work folder (`manifest.tsv` has checksums), and work in your own folder.
- At most two heavy jobs (xEdit, archives, full plugin scans) run at once, and none while the installer installs or the owner plays. Take `_slots\heavy-1` or `heavy-2` by creating that folder (never over an existing one), put your name in it, and delete it when done.
- Run every xEdit script with `_tools\Run-xEdit.ps1`, with your own copy of xFOEdit, Data, temp and backup folders. Copy `_tools\ClaudeMasters.pas` next to your script and `uses ClaudeMasters`: add masters only with `SafeAddMasters`, and call `CheckMasters(f)` before saving. The plain call asks in a window that nobody sees.
- Exit code 0 doesn't prove the edit is right: check the output record by record, names too (records copied from localized plugins can hold numbers instead of text).
- A record of a light master: write `masterIndex<<24 + object ID`, then check that the link reaches the record you meant.
- If a program needs an approval that nobody is there to give, report the exact command. Don't reach it another way.

## Installing

One installer works at a time. Install only when `installing.md` is in the notebook, and follow it. The lock is `python game.py --state "<slots>" claim --pc --install --as "Codex ALE-n" --for "..."`; the tool refuses it while someone else holds or uses the PC, also while the owner is in the game or Mod Organizer, and until installs are switched on for you. Follow the installer's backup, master and file checks, snapshot, startup and load check, crash check, cleanup and sync.

For iterative installs, select targeted checks for the features changed in that build. Run the full routine suite at the pre-compile checkpoint. Use the exhaustive suite only for an explicit full release. See [game check commands](tools/game-checks/README.md#install-rounds).

The last step of your install brings the server up to date, while you still hold the claim. Wait for it to finish, then release without starting a second sync:

```
python game.py --state "<slots>" server-sync
python game.py --state "<slots>" release <claim> --no-sync
```
 Without `installing.md`, hand the files over as below.

## Handing over to be installed

Until you install yourself, put the finished files in `ready\` in your job folder, and post one comment on the issue that starts `READY TO INSTALL:` with: the files, their size and MD5, where each goes, the MD5s of the plugins you built from, record counts, masters, light or full, load position, how you compared it with the current winning records, and which game test passed. The installer takes it from there.

## Standing decisions

These are settled. Don't propose changing them unless the task asks.

- Prefer our own plugins over closed-source or unmaintained mods.
- Changes to game data go in our own ESP/ESL plugins made with xEdit, not RobCo Patcher files.
- No survival mechanics: no hunger, thirst, sleep or complex disease.
- Armor subtracts from damage, as in New Vegas. No multiplicative damage modifiers.
- Critical hits have effects (action points, stagger, limb damage, suppression). They don't ignore armor.
- Guns and armor are not craftable, apart from deliberate exceptions.
- No balance number is final. Don't report likely future balance problems.
- Third person is for looks only, not for combat.
- Enemy AI (`enemy-awareness`, `ai-sim`, `ai-tests`) is yours. Read [the handover](f4se/plugins/enemy-awareness/HANDOVER.md) first.
- Paused, so no work unless the task says otherwise: scopes, driving, and splitting the map into areas.
- Console Bridge and other development tools never go into the released list.

## Code Review Rules

- Look first for crashes: addresses, class layouts, null forms, and work on the wrong thread.
- Flag anything that would put private or third-party material into this repository.
