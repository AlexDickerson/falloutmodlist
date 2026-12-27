# Message boxes, sleep and wait

Our own `MessageBoxMenu.swf` and `SleepWaitMenu.swf`, in the look of the inventory panel. They take the place of the game's files in `Interface`, so they need no plugin and no PrismaUI. The game still opens the box, and hands the answer to the script that asked.

Both pass the browser test below, and have run in a test copy of the game with simulated keys. Real key presses, mouse clicks on the keys row, a controller, a vendor trade, dialogue and the main menu are untested.

## What the player gets

- A box shows up to ten answers at once and scrolls through more. A long text gets a wider box, and scrolls too if it has to: past the first or last answer, up and down move the text.
- E, Enter or a click answers. A key held since before the box opened doesn't: the game keeps sending "key down" for it, so a key that is down in the first 0.6 s waits until it is let go. A pointer that already lies on an answer doesn't select it until it moves.
- If drawing in our look fails, the same box shows as plain text, because a script waits for the answer. This doesn't help if the game can't load the file at all.
- Sleep and wait: left and right change the hours, up and down go to morning (6), noon, evening (18) or midnight. The game only knows whole hours, so 21:05 plus nine is 06:05. The bar shows day and night, with the middle of the Commonwealth's sunrise and sunset.
- E and Enter start the hours. Tab and Escape cancel, or stop them. The game ignores a second start, so it doesn't matter if it handles the key too.
- Like the game's own screen, it goes up to 24 hours.

## Build

```
pip install fonttools skia-pathops
python build.py --royale <folder with jars> --playerglobal <playerglobal.swc> --tests <folder>
node tests/test.js <folder> <package @ruffle-rs/ruffle>
```

- `--royale`: Apache Royale's compiler 0.9.12 and what it depends on, from Maven (`org.apache.royale.compiler:compiler`).
- `--playerglobal`: Flash Player's library, such as `resources/flashlib/playerglobal32_0.swc` in the source of JPEXS Free Flash Decompiler.
- The result is `mod/Interface`. `swf.py` adds the fonts and packs the file with zlib, as the game's own files are.
- The test needs Playwright. `tests/*.as` play the game's part, with the HUD color as a tint, and leave pictures next to the files.

## How it works with the game (1.10.163)

- The game looks for `Menu_mc` and tints all of it in the HUD color. So `Screen.as` has three layers: what gets the HUD color is drawn white in `Menu_mc`, and the glass, the white text and the text on the selection bar lie in layers behind and in front of it.
- The game only shows what lies within the bounds of some clips in `Menu_mc`: `BGRect_mc` and `BGRectBlack_mc` for message boxes, `ButtonHintBar_mc` and `BGRect_mc` for sleep and wait. Anything else is cut off, so they are kept as large as the drawing.
- Message box: the game sets `bodyText`, fills `buttonArray` with `{ text, buttonIndex }`, without the answers whose conditions fail, and calls `InvalidateMenu`. The answer goes to `BGSCodeObj.onButtonPress(buttonIndex)`. If another box waits, the game shows it before that call returns.
- Sleep and wait: the game reads and sets `hours`, calls `SetSleeping`, `SetWaiting`, `SetCurrentTime` and `ModifyHours(-1)` for each hour that passes. It answers the keys for OK and cancel itself.

The fonts are M PLUS 1 Code, under the license in `fonts/OFL.txt`. Nothing here comes from FallUI or from the game's files.
