# Console Bridge

Runs Fallout 4 console commands from text files and writes back what the console printed. It is a development tool. Keep it out of the Wabbajack list.

Needs Address Library for F4SE Plugins. The log is `ConsoleBridge.log` in the F4SE log folder.

## Use

Everything is in `Documents\My Games\Fallout4\F4SE\ConsoleBridge`.

A game started as one of several copies (`IRONMAN_COPY=n`) uses `F4SE\AITests\copy-n\ConsoleBridge` instead. [tools/game-slots](../../../tools/game-slots) starts such copies and sends them commands.

1. Wait for `ready.json`. It appears once the game's data is loaded, at about the main menu. It is left behind when the game closes, so check that the game is running too.
2. Write `inbox\<id>.tmp` with one command per line, then rename it to `<id>.txt`. Lines that start with `#` are skipped. Use a new id each time.
3. Read `outbox\<id>.json`.

```json
{"id":"test1","error":"","results":[
{"command":"player.getav health","error":"","output":"player.getav health\nCommand: player.getav health\nGetActorValue: Health >> 109.43\n"}]}
```

- `output` is what the console printed until it was quiet for a quarter second, or for at most three seconds. It has one line per message and starts with the console's echo of the command.
- The game prints other messages too, such as `GetGlobalValue >> 0.00` when it evaluates conditions, and those can appear in any output. Don't take an unfamiliar line as the command's result.
- The outer `error` means the request was not run, or the game closed during it. The inner one is about a single command. A command the game itself rejects has no `error`; the game's message is in `output`.

Lines that start with `!` are for tests. The bridge answers them itself:

| Line | Does |
| --- | --- |
| `!state` | The player's place, health, action points, carry weight, open menus and gun, as JSON. The gun has its loaded rounds, ammo, damage, mode, attachments and where it is on screen |
| `!press PrimaryAttack 0.5` | Holds a control for that many seconds, 0.1 if left out. `Forward+Sprint 3` holds two, the second one starting 0.2 s later. `78` is a key by its number, here N, and `13:Accept` one with the name a menu knows it by. It answers at once |
| `!wait 2` | Waits, for example for a press to end |
| `!aim FF000A12 Head` | Turns the player toward a reference, by its bone or by its chest |
| `!id mwiim4.esp 000001` | The number a form has with today's load order |
| `!actors` | The actors nearby as JSON: number, base, name, distance, health, dead, in combat |
| `!threads 30` | Sends F4SE tasks for that many seconds and counts how many overlapped with the player's update, as JSON. `update_share` is the part of the time that the update takes: about that share would overlap if nothing kept the two apart. `inside` counts tasks that the update itself ran |

A press goes into the list of events that the game hands to its menus, its controls and the camera each frame, so it reaches other plugins like a real key, also while the window is in the background. Until the first `!press`, nothing about input is touched.

Commands run in order on the main thread. The game must be processing tasks, so a request can wait up to 50 seconds per command during loading or while the game is paused. Requests left from before the game started are refused.

`qqq` works, but its response is only written at the next start, as a closed-during-request error.

Anything that can write to that folder can run console commands in the game. There is no network access.
