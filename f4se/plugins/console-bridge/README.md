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

Commands run in order on the main thread. The game must be processing tasks, so a request can wait up to two minutes per command during loading or while the game is in the background. Requests left from before the game started are refused.

`qqq` works, but its response is only written at the next start, as a closed-during-request error.

Anything that can write to that folder can run console commands in the game. There is no network access.
