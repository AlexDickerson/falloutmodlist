# Site Markers

Marks places and objects while walking through the game, with a note on each, and writes them to a file. The notes say what to add, remove or change there. It is a development tool. Keep it out of the Wabbajack list.

Needs Address Library for F4SE Plugins and PrismaUI F4. Without PrismaUI markers can still be placed, but don't show and get no notes. The log is `SiteMarkers.log` in the F4SE log folder.

## Use

F7 starts and ends marking. The key can be changed in MCM. While marking, the gun doesn't fire and these keys belong to the tool:

| Key | Does |
| --- | --- |
| Left click | Places a marker in the middle of the screen and asks for a note. Enter saves it, also empty. Esc removes the marker again |
| Right click | Adds a point to the marker placed or edited last, for a road, a ridge or the outline of an area. Without one it places a new marker |
| E | Changes the note of the marker nearest to the middle of the screen, which is shown in white |
| Delete | Removes that marker |
| Backspace | Takes back the last change, up to 50 |

It is a key and not a gun because it then works with any weapon or none, and from the free camera (console: `tfc`).

A ray finds what a bullet would hit. It can't mark sky, water, things without collision such as grass, or land that the game hasn't loaded, more than about two cells away.

## The file

`Documents\My Games\Fallout4\F4SE\SiteMarkers\<editor ID>.json`, one per worldspace or interior, written after every change. It isn't part of the save game. A test copy (`IRONMAN_COPY=n`) writes to `F4SE\AITests\copy-n\SiteMarkers`.

It is read again whenever marking starts, so move a file away once its markers are dealt with. Don't change it while marking is on. A file that can't be read is renamed to `.unreadable-1`, never overwritten.

```json
{"format": "site-markers", "version": 1,
 "place": {"type": "worldspace", "editor_id": "Commonwealth", "form": {"plugin": "Fallout4.esm", "id": "00003C"}},
 "next": 2,
 "markers": [{"id": 1, "note": "remove this wreck", "created": "2026-12-28T16:00:00Z", "changed": "2026-12-28T16:00:09Z",
  "points": [{
   "pos": [-102180.4, -15288.6, 7058.1], "normal": [0.0, 0.0, 1.0],
   "surface": "object", "layer": 1,
   "hit": {"form": {"plugin": "Fallout4.esm", "id": "04914A"}, "runtime_id": "0004914A",
           "base": {"form": {"plugin": "Fallout4.esm", "id": "0212C5"}, "type": "STAT", "editor_id": "", "name": "", "model": "..."},
           "pos": [0, 0, 0], "rot": [0, 0, 0], "scale": 1.0},
   "near": [],
   "eye": [0, 0, 0], "direction": [0, 1, 0], "player": [0, 0, 0],
   "cell": {"form": {"plugin": "Fallout4.esm", "id": "00DA5B"}, "editor_id": ""}}]}]}
```

- Coordinates are the game's own units, z up. Angles are in radians, as the game stores them.
- `id` stays the same for good and is not used again after a marker is deleted. A deleted marker is gone from the file.
- `points` has one entry for a place, and more for a line or an outline, in the order they were placed. Whether it is closed is up to the note.
- `surface` is `land` for the ground itself and `object` for all else. `layer` is the game's collision layer.
- `hit` is the object that the ray met, or `null` if the game couldn't say. It merges many buildings and rocks into one shape per cell.
- `near` has up to six objects whose box is around the point, described like `hit`: statics first, because only those are merged, and the smallest first. Use it when `hit` is `null`, with the note.
- `form` has the plugin that a record comes from and its number there, without the part that depends on the load order. It is `null` for what the running game made, such as something placed from the console.
- `editor_id` is empty for most objects, because the game drops it. Look the form up in the plugin instead.
- `eye` and `direction` are the camera's, `player` is where the player stood.

## How it works

- The direction and the places on screen come from the camera's own matrix (`Geometry.h`), so what the cross covers is what gets marked.
- The box for `near` is the object bounds of its base record, turned and scaled like the reference.
- The work is done in the player's update. The free camera stops that, so then it is done when the menus get their input (`MenuInput`).
- The ray goes on through trigger boxes and other shapes that can't be seen (`IsUnseen`).
- The game's player controls and camera don't get to see the tool's keys while marking (`Withheld`).
- The pause menu opens when Esc is let go, also while a page has the keyboard. So the game doesn't get to see that of the Esc that closes the note (`IsNotesEscape`).
- `src/PrismaUI_F4_API.h` is PrismaUI's own header, unchanged, which its authors offer for copying into other projects.
