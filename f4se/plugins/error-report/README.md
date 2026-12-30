# Error Report

One key (F8, set in MCM) collects a report about a bug: the frame on screen, a note, the state of the game, the load order, the PC's parts and the logs. A page shows every file first, and any can be left out. The report is a folder in `Documents\My Games\Fallout4\F4SE\ErrorReports\`, named by the time in UTC. **Nothing is sent anywhere.** Sending to a service comes later.

Before the page opens, the Windows account name, PC name, user folder paths and email addresses are taken out of all text (`src/Clean.h`). It knows only these patterns.

- The page is drawn by PrismaUI. Without it, the key saves everything at once, without a note.
- The key works once a game is loaded. It does nothing on the main menu, on a loading screen or while another PrismaUI panel is open.
- Logs: those written since the game started. If there is a crash log of the last seven days, also that one and the logs of the launch before.
- Saves and memory dumps are never part of a report.

`UNVERIFIED`: the plugin swaps slot 8 (`Present`) in the table of the game's swap chain to read the finished frame. HDR frame formats give no screenshot.

Tested in the game on 2026-12-30: the key, typing, viewing a file, saving, the screenshot (with the list's other plugins) and the game state. Closing the page holsters a drawn gun; why is not known yet.
