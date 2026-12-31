# Server slots

Up to four more copies of the game on a Linux server, under Proton. The queue stays on the PC and the commands are the same:

```
python game.py claim --server --as "Fix the reload" --for "shout test" --slots 2 --wait 15
python game.py run s3fa91c --plan plans --out results\0.3.2
python game.py release s3fa91c
```

`run`, `start`, `send`, `picture`, `stop`, `renew` and `release` work as for the PC's slots, with `--list` and `--no-ui` too. Results come in the same layout, so `report.py` and `frames.py` read them. A claim of the server's starts with `s`.

An outside agent (Codex) tests here. A claim on the PC is refused for a name that starts with `Codex`, except until 2026-12-31 5:00 ET (`CODEX_PC_UNTIL` in `game.py`): plain slots with its own list, at most 15 minutes, never ahead of or alongside a waiting claim, and never the whole PC. Its rules are in [AGENTS.md](../../AGENTS.md#testing-in-the-game-on-the-server).

Server claims don't count against the PC: they go on while the game is played or another program is open, and they never hold up an install. They are in `server-state.json`, apart from `state.json`, so that an older copy of the tool doesn't see them. `stop-all` ends them too.

Keep on the PC: pictures whose exact lighting or settings matter, frame rate measurements, panels (PrismaUI is always left out there), and anything that uses a mod with "(personal)" in its name, which never goes to the server.

## Enemy AI tests

They may use all four server copies while no server test is waiting. On the PC the limit of three for all AI tests together stays.

So that a test which arrives later gets a copy soon, take the fourth copy as a claim of its own, and only when `status` shows no server test waiting:

```
python game.py claim --server --as "..." --for "..." --slots 1 --minutes 15
```

Give it plans that end within 15 minutes, don't `renew` it, and `release` it after that one run. A running test keeps its claim past the booked time, so the tool doesn't enforce this.

## Pictures

```
python game.py start s3fa91c --visit DebugRange
python game.py send s3fa91c "player.additem f 10" "!wait 2"
python game.py picture s3fa91c --out pictures\\m4-side.jpg --note "does the front sight sit on the handguard?"
```

`picture` saves what the copy shows at that moment and adds it to the screenshot review (Test room > Screenshots) under the claim's `--as`, marked "From the server (slot N)". Without `--note` the claim's `--for` is the note; `--no-review` only saves the file. `--copy N` picks the copy, and `--out` must be a new `.jpg`.

- Look at the file before you report what it shows. Set the scene with `send` first and wait in it for the game to draw (`!wait`).
- It watches the window for 4 s (`--settle`) and keeps the last frame, because the first ones can be what was on the server's screen before. A game that doesn't draw (`run --draw-every 0`) gives an old picture.
- The size is the copy's window, at the server's low settings. A claim's `--list` can set a larger one with `ini` (`iSize W`, `iSize H`), but see that the four copies share the graphics card.
- The review is `Couch View\screenshots.py`, two folders up from the slot folder, or `"review"` in config.json.
- Not for panels (no PrismaUI), mods with "(personal)" in their name, or anything where the lighting or the settings must match the played game.

## The mod list

The server holds the installed list. A claim is refused ("not now") while its version differs from the PC's, so after an install:

```
python game.py server-sync                 wait for it
python game.py server-sync --background    return at once, exit code 0 also if the server is down; output in server-sync.log
python game.py server-sync --stop          end a running one, before the mods change
```

- It only reads on the PC, sends what differs, and removes what the list no longer has. With nothing changed it takes a few seconds, and a few hundred MB take well under a minute. It is capped at 50 MB/s.
- Releasing a `claim --pc --install` starts the sync in the background, so nobody has to. `release --no-sync` leaves it out, for a half done or rolled back install, or when Alex plays next. `status` says if the last sync failed.
- A sync refuses a list in which a plugin needs one from a "(personal)" mod.
- `claim --pc --install` stops a running sync by itself. A stopped or cut off sync leaves the server without a version, and the next one finishes the job.
- New server claims wait while it runs, and it waits for running server copies to end.
- The version check covers plugins, DLLs and the profile's lists, as `installed.json` does. Run a sync after changing only textures or scripts too.

A claim's `--list` changes are made in that copy's own tree, which is links to the shared one. F4SE and MCM settings files and the cell offset cache are real files there.

## Looking inside the game

`debug` reads a running server copy's memory and stops it once at a function. It works only on a claim of your own, and it finds the game by the claim's slot, never by a name or a process number.

```
python game.py debug s3fa91c read 0x5ac3e0:32 @0x6ffff21d41e0:16          memory, without stopping the game
python game.py debug s3fa91c break 0x4f3410 --seconds 30 --mem rcx:64     wait for the first call, report, go on
python game.py debug s3fa91c detach                                       end a waiting breakpoint
```

`--copy N` before `read`, `break` or `detach` picks the copy. An offset counts from the start of Fallout4.exe in memory, which moves with every start, so it is the same number as in the Address Library for the installed game. `--mem` takes an offset, `@address` or a register, with `+n` and `:bytes` (64 if left out, at most 4096).

A breakpoint reports once, at the first hit: the thread, the backtrace (by Windows' unwind data, as `fallout4+offset` or `name.dll+offset`), the registers and the memory asked for. While it waits, send the console command that leads there from a second shell. It is refused inside a function, because a breakpoint in the middle of an instruction crashes the game; `--inside` allows it for an offset that you know is an instruction's first byte.

To log every call of a function, don't use this: write a small F4SE plugin that hooks it, build it and load it with `claim --list`. It doesn't stop the game.

**What keeps the game alive.** `server_debug.py` (copied to the server when used) holds the threads with ptrace and takes the breakpoint out at the first hit, after `--seconds`, when the PC's command ends or the connection drops, after 15 s without a sign of the PC, and on `detach`. A second process puts the byte back if the debugger is killed. If both are killed, the byte stays until `debug <claim> detach`; a call of the function before that crashes that copy. Each of these was tried on the server. Don't use winedbg instead: killing it while it waits kills the game.

## config.json

```json
"server": {
  "ssh": ["ssh", "-i", "<key file>", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "<user>@<server>"],
  "folder": "<the server's folder for all this>",
  "slots": 4,
  "time_zone": "EST5EDT",
  "leave_out": [],
  "upload_mb_per_second": 50
}
```

`time_zone` has to be a name that Linux and Windows both read. With one such as `America/New_York`, plugin logs are in UTC and `report.py` can't match them to the runs.

## Setting up a server

The folder needs:

| | |
| --- | --- |
| `game/` | the plain game (the GOG copy, which needs no store client) |
| `base/` | a copy of it, made with `cp -al`; `server-sync` puts the mods there |
| `prefix/` | a Wine prefix made by umu-launcher |
| `proton/` | one GE-Proton build |
| `umu/umu/umu-run` | umu-launcher's zipapp |

It also needs an NVIDIA driver, Python 3, an X screen on `:1` whose authority file is `/run/claude-x/auth`, and a silent ALSA device if there is no sound card (without one the game crashes at the start). `server-sync` copies `server_agent.py` there and takes `msvcp140_atomic_wait.dll` from the PC's Windows, which AITestRunner needs.

A copy that the PC stops asking about is ended after three minutes, and one is ended if the server runs short of memory. Four copies were measured at 60 fps each (2026-12-30, 51 checks, 12 of 31 GB memory still free), with about 3.5 GB of memory and 1.1 GB of video memory per copy at 640x360 and low settings.
