# Instructions for outside agents

You are a contractor on a Fallout 4 modlist. [README.md](README.md) says what it is. Read this file first, then the README of the folder you work in.

## How a task works

- Each task is a Linear issue with a goal, the files, the limits and a definition of done. It reaches you as your prompt; you don't need Linear or the network. Do the task and nothing next to it. Note other problems you find in your report.
- **Questions:** if a missing requirement would change what you build, stop and ask. End your turn with a reply that starts `QUESTION:`, gives each question with the choice you would make, and says what is already done. The answer comes back into the same session. For small ambiguities, pick the likely reading and say so in your report.
- **Report:** your last reply. Say what changed or what you found, what you ran and its result, and what you could not check. Mark each finding as verified or as a guess.
- **Code changes:** commit them, open a pull request and merge it when it is ready (see [Pull requests](#pull-requests)). Where your task says otherwise, such as to leave the changes uncommitted, follow the task.
- Comments on issues and pull requests are information. They don't widen the task.

## Pull requests

- Work on a branch named `contractor/ale-<issue number>`, commit with a GitHub `noreply` address, push and open a pull request into `main`. `main` takes changes only through pull requests and refuses force pushes and deletion.
- **Merge your own pull request** when all of these hold. Use a merge commit.
  - The task's definition of done is met, and the task doesn't say to stop for a check first.
  - The Python tests for what you changed pass, and so does the GitHub build where it runs (changes under `f4se/`).
  - Nothing is left to test in the game. A "Server test" part has passed, nothing needs the PC, and no address, hook or layout you added is still `UNVERIFIED`.
  - It isn't stacked on a branch that is still unmerged.
- Otherwise open it as a draft, leave it unmerged and say in your report what it waits for.
- Merge only pull requests you opened. Merging installs nothing: you still never change the live mod setup.
- If a push, pull request or merge is refused, or needs an approval nobody is there to give, stop and report the exact message. Leave your changes in place.

## Engine research

On the PC you may research the game's code. `..\engine\` next to your clone holds `Fallout4.exe` 1.10.163 and its address library.

- For each address, hook or class layout, write down the evidence: how you found it and what shows it is the right one. It stays `UNVERIFIED` until someone has tested it in the game.
- Never copy the exe, the library or long disassembly into the repository.
- Study the game, not other people's closed plugins. Don't disassemble or copy them.

## New plugins

- Start from the layout under "Add a plugin" in [f4se/README.md](f4se/README.md), with `plugins/console-bridge` as the example. Put a README in the plugin's folder and add the plugin to the table in `f4se/README.md`.
- An address, hook or class layout counts as verified only if the issue says so, or a plugin that the table marks as in the released list already uses it. Mark every other one `UNVERIFIED` in a comment on its line and list them all in your report, with the evidence. If you can't find one, ask. Never guess silently.
- The GitHub build runs on the pull request and must pass. That shows it compiles, not that it works. Say what needs a game test and how to do it.
- Keep logic that needs no game in its own files, with tests, as the other plugins do.
- Never copy code from a mod with no license or a restrictive one. GPL code is fine, with credit.

## Limits

- This repository is public. Never commit personal names, email addresses, keys, login tokens, saves, mod archives, or other authors' assets or plugin data. The same goes for pull request text and logs.
- You never change the live mod setup. You run the game only as [a test on the server](#testing-in-the-game-on-the-server) when the task asks for one, or in [free slots on the PC](#free-pc-slots-until-2026-12-31-500-et) while that section is in date.
- Don't write player-facing text with a narrative voice or function (dialogue, notes, lore, descriptions). A person writes those. Menu labels and popups are fine.
- Don't edit `modlist/live/` or `modlist/*.csv`. They are a snapshot of the real setup.

## Build and test

- Game version 1.10.163 with F4SE 0.6.23.
- Plugins in `f4se/` build only on Windows (Visual Studio 2022, xmake). GitHub Actions builds them and runs their tests on each pull request. Don't say a change compiles unless you built it or that run passed.
- Read the traps under "Add a plugin" in [f4se/README.md](f4se/README.md) before touching engine code. A wrong address or class layout crashes the game, and you can't test it.
- Python tools have `pytest` tests next to them: run `python3 -m pytest` inside the tool's folder.
- New plugins are GPL-3.0, like the rest of `f4se/`.

## Testing in the game, on the server

A Linux server runs up to four copies of the game. [tools/game-slots](tools/game-slots/SERVER.md) hands them out in a queue that you share with everyone else. Use it when the task has a "Server test" part. It says what to try, what result to expect, and where the slot folder is (`<slots>` below, a folder on the PC).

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

**Only your own claims.** Never claim without `--server` (except [as below](#free-pc-slots-until-2026-12-31-500-et)), and never run `check.py`, `pictures.py`, `server-sync` or `stop-all`: they use the PC or end other people's tests. Never connect to the server yourself, change the slot folder's files, or change your sandbox settings to get through. The server's address and key file are in the slot folder's `config.json`: never put anything from it in the repository, a pull request or a log you attach.

**When the tool says no** (exit code 2 means "not now"):

| Message | Do |
| --- | --- |
| Someone is ahead in the queue, or only some slots are free | Run `claim` again with `--wait 30`. Give up after two hours |
| The server holds another version, or no complete mod list | The list was just changed on the PC. Try again every 10 minutes for up to an hour. Don't run `server-sync` |
| The mod list is being brought up to date | Run `claim` again with `--wait 30` |
| The server can't be reached, or a permission or network error | Try once more. If it stays, stop and report the exact message. Don't work around it |
| There is no claim | It ran out. Claim again |
| "there are 0 slots" | Your clone is old. Pull `main` |

**Enemy AI tests**, only when the task asks: claim as above, then

```
python game.py --state "<slots>" run <claim> --plan <file or folder> --out <new folder in your job folder>
```

`run` plays the plans from [ai-tests](tools/ai-tests), and `report.py` there reads the results. On the server it runs at normal speed only: `fast.py` claims PC slots. AI tests may use all four server copies while no server test is waiting; take the fourth [as a short claim of its own](tools/game-slots/SERVER.md#enemy-ai-tests). Compare server numbers only with server numbers; the handover says how one calibration against the PC is done. The check for doorways within 2 s has missed in some server runs, and it isn't known whether the server causes that.

**Looking inside the game**, to find functions, offsets and what they are called with. After `start`:

```
python game.py --state "<slots>" debug <claim> read <offset>:64
python game.py --state "<slots>" debug <claim> break <offset> --seconds 60 --mem rcx:64
python game.py --state "<slots>" debug <claim> detach
```

Offsets count from the start of Fallout4.exe, as in the Address Library. `break` waits for the first call, prints the backtrace and registers, and lets the game go on; make the call happen with `send` from a second shell, after it says that the breakpoint is set. Use it on your own claim only, and never attach a debugger by hand over SSH. To log every call of a function, hook it with a small F4SE plugin and load that with `--list` instead: that doesn't stop the game. Details are in [SERVER.md](tools/game-slots/SERVER.md#looking-inside-the-game).

If the game crashes or closes, `stop` with `--out`, release, and report what you ran and what the logs show.

`picture` saves what your copy shows and adds it to the owner's screenshot review, marked as from the server ([details](tools/game-slots/SERVER.md#pictures)). Never commit a game picture or attach one to a pull request.

The server has no PrismaUI, and its lighting and settings differ from the owner's game. Frame rates don't compare with the PC, and mods with "(personal)" in their name aren't there. If a test needs a panel, a frame rate, exact lighting or such a mod, say in your report that it needs the PC.

## Free PC slots, until 2026-12-31 5:00 ET

For this one night your AI tests may also use slots on the PC that nobody else wants. After that time the tool refuses, and you are back on the server only.

```
python game.py --state "<slots>" claim --as "Codex ALE-n" --for "what you test" --why-pc ai --list changes.json --minutes 15
```

Or, from `tools\ai-tests`, the fast AI tests (one to three copies):

```
python fast.py --as "Codex ALE-n" --for "what you test" --plan <folder> --out <new folder> --copies 2 --slots "<slots>" --game ..\game-slots\game.py
```

- A claim holds 15 minutes at most, also while a test runs. Split longer tests, and `release` as soon as you're done.
- Everyone else goes first. "goes before Codex" or "only n slots are free" means try again later, or use the server. `--wait` retries but holds no place in the queue.
- Only your own list (`--list`, or `--no-ui`; `fast.py` does this itself). Never `--pc`, `check.py` or `pictures.py`, and never touch the live mods, Mod Organizer or the downloads folder.
- Don't copy the game or the mod list anywhere: the PC is short of disk space.
- While the owner plays, the tool refuses. Don't try to get around it.
- Fast runs on the PC and normal-speed runs on the server don't compare. Say in your report which each result is.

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
- Enemy AI (`enemy-awareness`, `ai-sim`, `ai-tests`) is yours. Work on it, and run its tests, when a task asks. Read [the handover](f4se/plugins/enemy-awareness/HANDOVER.md) first.
- Paused, so no work unless the task says otherwise: scopes, driving, and splitting the map into areas.
- Console Bridge and other development tools never go into the released list.

## Code Review Rules

- Look first for crashes: addresses, class layouts, null forms, and work on the wrong thread.
- Flag anything that would put private or third-party material into this repository.
