# Server slots

Three more copies of the game on a Linux server, under Proton. The queue stays on the PC and the commands are the same:

```
python game.py claim --server --as "Fix the reload" --for "shout test" --slots 2 --wait 15
python game.py run s3fa91c --plan plans --out results\0.3.2
python game.py release s3fa91c
```

`run`, `start`, `send`, `stop`, `renew` and `release` work as for the PC's slots, with `--list` and `--no-ui` too. Results come in the same layout, so `report.py` and `frames.py` read them. A claim of the server's starts with `s`.

An outside agent (Codex) tests here only: a claim on the PC is refused for a name that starts with `Codex`. Its rules are in [AGENTS.md](../../AGENTS.md#testing-in-the-game-on-the-server).

Server claims don't count against the PC: they go on while the game is played or another program is open, and they never hold up an install. They are in `server-state.json`, apart from `state.json`, so that an older copy of the tool doesn't see them. `stop-all` ends them too.

Keep on the PC: pictures that need the usual settings, frame rate measurements, panels (PrismaUI is always left out there), and anything that uses a mod with "(personal)" in its name, which never goes to the server.

## The mod list

The server holds the installed list. A claim is refused ("not now") while its version differs from the PC's, so after an install:

```
python game.py server-sync                 wait for it
python game.py server-sync --background    return at once, exit code 0 also if the server is down; output in server-sync.log
python game.py server-sync --stop          end a running one, before the mods change
```

- It only reads on the PC, sends what differs, and removes what the list no longer has. With nothing changed it takes a few seconds, and a few hundred MB take well under a minute. It is capped at 50 MB/s.
- `claim --pc --install` stops a running sync by itself. A stopped or cut off sync leaves the server without a version, and the next one finishes the job.
- New server claims wait while it runs, and it waits for running server copies to end.
- The version check covers plugins, DLLs and the profile's lists, as `installed.json` does. Run a sync after changing only textures or scripts too.

A claim's `--list` changes are made in that copy's own tree, which is links to the shared one. F4SE and MCM settings files and the cell offset cache are real files there.

## config.json

```json
"server": {
  "ssh": ["ssh", "-i", "<key file>", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "<user>@<server>"],
  "folder": "<the server's folder for all this>",
  "slots": 3,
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

A copy that the PC stops asking about is ended after three minutes, and one is ended if the server runs short of memory. Three copies were measured at 60 fps each, with about 3.5 GB of memory and 1.1 GB of video memory per copy at 640x360 and low settings.
