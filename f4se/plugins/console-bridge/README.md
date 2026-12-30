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

- `output` is what the console printed until it was quiet for a quarter second, or for at most three seconds. Commands that change something and print nothing (`setpos`, `disable`, `additem` and the others in `src/Quiet.h`) need only 50 ms of quiet. It has one line per message and starts with the console's echo of the command.
- The game prints other messages too, such as `GetGlobalValue >> 0.00` when it evaluates conditions, and those can appear in any output. Don't take an unfamiliar line as the command's result.
- The outer `error` means the request was not run, or the game closed during it. The inner one is about a single command. A command the game itself rejects has no `error`; the game's message is in `output`.

Lines that start with `!` are for tests. The bridge answers them itself:

| Line | Does |
| --- | --- |
| `!state` | The player's place, where they look (`look`: heading, and degrees down), health, action points, carry weight, open menus, camera, animation variables and gun, as JSON. `camera` is `first_person`, `iron_sights`, `third_person`, `idle` (the game switches to it by itself after a while without a key), `other` or `none`. The gun has its loaded rounds, ammo, damage, mode, attachments, where it is as seen from the camera (`place`, which is off while the player moves) and where it is on the first person body (`on_body`). `animation` has the graph variables that decide whether the gun can be raised and reloaded |
| `!graph iSyncGunDown bEquipOk Speed:f` | Reads any variables of the player's animation graph. A name starting with `i` is read as a number, with `f` as a fraction, any other as true or false, unless `:i`, `:f` or `:b` says otherwise. `null` means the graph has none by that name. `active` and `graphs` say which of the player's graphs answered |
| `!notify weaponDraw` | Sends the graph an event, and says whether it `accepted` or `refused` it. An accepted event takes effect |
| `!press PrimaryAttack 0.5` | Holds a control for that many seconds, 0.1 if left out. `Forward+Sprint 3` holds two, the second one starting 0.2 s later. `78` is a key by its number, here N, and `13:Accept` one with the name a menu knows it by. It answers at once |
| `!turn 600 0 0.5` | Moves the mouse: counts a second to the right and down, then seconds. How far the view turns depends on the sensitivity, so read `look` before and after. It answers at once |
| `!wait 2` | Waits, for example for a press to end |
| `!aim FF000A12 Head` | Turns the player toward a reference, by its bone or by its chest |
| `!id mwiim4.esp 000001` | The number a form has with today's load order |
| `!actors` | The actors nearby as JSON: number, base, name, distance, health, dead, in combat |
| `!item mwiim4.esp 000001 \| mwiim4.esp 000210` | The numbers of an item with these parts on it, as JSON: damage, ammo, capacity, mode, speed, range, weight, keywords and so on. See below |
| `!render mwiim4.esp 000001 \| views=side,front \| as=m4` | A picture of it, and the same numbers |
| `!roll Fallout4.esm 0001F7 \| count=1000 \| level=20` | Rolls a leveled list that often, and counts what comes out |
| `!give mwiim4.esp 000001 x2 \| Fallout4.esm 01F673 x100` | Puts all of these into the player's inventory, without messages in the game. A part arrives as its loose item, a gun with the parts it comes with. Answers with what was added and what failed. It changes the game, so only the test that has the game may use it |
| `!threads 30` | Sends F4SE tasks for that many seconds and counts how many overlapped with the player's update, as JSON. `update_share` is the part of the time that the update takes: about that share would overlap if nothing kept the two apart. `inside` counts tasks that the update itself ran |

A press goes into the list of events that the game hands to its menus, its controls and the camera each frame, so it reaches other plugins like a real key, also while the window is in the background. Until the first `!press` or `!turn`, nothing about input is touched.

Commands run in order on the main thread. The game must be processing tasks, so a request can wait up to 50 seconds per command during loading or while the game is paused. Requests left from before the game started are refused.

`qqq` works, but its response is only written at the next start, as a closed-during-request error.

Anything that can write to that folder can run console commands in the game. There is no network access.

## Questions during someone else's test

`ConsoleBridge\questions` is a second set of the same folders, with a thread of its own. It takes only `!item`, `!render`, `!roll` and `!id`, and runs next to the commands of the test that has the game. Its pictures are deleted when the next game starts. From outside, use `ask.py` in [tools/game-slots](../../../tools/game-slots).

## Items that nobody holds

`!item`, `!render` and `!roll` put the item together in memory with the game's own functions. Nothing is spawned, equipped or fired, so another test can go on in the same game meanwhile. They still run on the game's main thread for a moment, and a broken model can crash the game.

Fields are separated by `|`. The first is the item, as its plugin and form number. For `!render` it can be a file instead: `model=Weapons\10mmPistol\10mmPistol.nif`. The others are parts to put on, in any order, and options:

| Option | What it does |
| --- | --- |
| `bare` | Leaves out the parts that the item comes with. Otherwise it is the default build, with the asked parts in place of its own |
| `worn` | For armor: on a body, front, side and back. Armor among the parts is worn with it |
| `female` | The female body and models |
| `views=side,front` | Up to eight of `side`, `left`, `front`, `back`, `top`, `bottom`, `angle`, in one picture: below each other, or beside each other for tall things such as people. All have the same scale. `side` if left out |
| `width=1280` | The width of the picture in pixels |
| `scale=12.5` | Pixels per game unit instead, so that several pictures can be compared |
| `as=m4` | The name of the picture, `render` if left out. A picture of the same name is replaced |
| `pause=4000` | For `!render`: waits that many milliseconds after each step and writes the step to the log, to look for a fault with a tool from outside |
| `count=100`, `level=1` | For `!roll` |

- An item that comes in versions, such as light and heavy armor, is the default one. Name the size as a part for another.
- `refused` lists the asked parts that aren't on the item in the end, because it has no place for them.
- The pictures are PNG files in `ConsoleBridge\pictures`. The answer has the path, the size of the item in game units, and where each view is.
- `missing_models`, `missing_textures` and `not_drawn` say what isn't in the picture. `soft_textures` came in smaller than they are in their file. `main_thread_ms` is what it cost the running game, and `longest_step_ms` the longest single stop.
- The plugin draws with its own light and shaders. Shape, fit, pattern and hue can be judged. Colors are paler and brighter than in the game (its preview shows a blue jumpsuit about twice as vivid), and gloss only shows whether something shines. So narrow a choice of paints down here, and make it with the game's own preview. There are no reflections, glow or glass effects, and faces and hair are left out. A worn outfit has no head and stands in the pose its files were made in, and skin that clothes would hide can show through. Surfaces are drawn from both sides, so a hole that the game shows can look closed.
- Parts that a mod hides with a fully transparent texture are listed as shapes, though nothing of them shows.
- The numbers have no perks, ammo effects or armor in them.
