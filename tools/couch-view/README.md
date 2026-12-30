# Couch view

A page for a laptop on the home network that shows the running test copies, up to 15 pictures a second each, with the thread and purpose of each from [game-slots](../game-slots). Copies on the [Linux server](../game-slots/SERVER.md) show as "Server copy 1" to 3 when the slot tool's `config.json` names a server, 10 pictures a second, through `server_copies.py` here and `server_grab.py` there, which `game.py server-sync` copies to the server. Click a picture to enlarge it, click again or press Escape to go back.

```
powershell -ExecutionPolicy Bypass -File install.ps1 -To "<Stream Work>\Couch View" -Slots "<the slot tool's folder>"
```

The installer builds `couch_capture.exe`, so it needs Visual Studio's C++ tools and a Windows SDK.

Then run `Add firewall rule.cmd` in that folder once (it asks for admin), and open a link from `Laptop link.txt` on the laptop.

- The scheduled task **Fallout couch view** starts it at sign-in, hidden and without admin.
- Without the firewall rule it listens on this PC only (`http://127.0.0.1:8765/?key=...`), so Windows never asks about it.
- The rule allows TCP 8765 to that one `pythonw.exe` from the local subnet, on any network profile.
- Every request needs the key in `app\key.txt`. The page is plain HTTP, so someone who can read the network's traffic could read the key.
- `couch_capture.exe` takes the pictures with Windows Graphics Capture, one process for each copy being looked at. It works on covered windows without activating them. A minimised window gives none.
- Pictures are taken only while a page is open and visible, and only of `Fallout4.exe` windows, the played game included if it runs. It serves no files.
- It only reads: no window is activated, and the slot tool's lock is never taken.
- A grey picture marked "old" didn't arrive or didn't change for a while. A test with `--draw-every 0` draws no world, so it stands still.

**Switching it off:** `Disable-ScheduledTask "Fallout couch view"; Stop-ScheduledTask "Fallout couch view"`, and `Remove firewall rule.cmd`. To remove it for good: `Unregister-ScheduledTask "Fallout couch view"`. A new key: delete `app\key.txt`, run `install.ps1` again.

`python -m pytest` tests it without Windows or the game.
