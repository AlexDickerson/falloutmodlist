# Site editor (prototype)

Edit an encounter site by hand in the Godot editor, with the game's own pieces, and export it to a plugin.
Godot 4.8 (portable), Terrain3D 1.1.0, headless Blender with PyNifly to convert the meshes. Dev only.

## Using it

- Fly: hold the right mouse button and use WASD.
- Palette: the game's model folders, a search box over editor ID and folder, favourites and recently placed.
- Place: pick a picture in the palette, click the ground. R turns it, Esc stops.
- Move: click a piece, press W and drag. Turn: E. Delete: Del. "Drop selected to ground" puts it back down.
- Ground: "Sculpt the ground", then raise or lower with the tools left of the view.
- EXPORT writes the hand work into the site folder and builds the plugin.

## Setting up

```
python library.py <game Data folder> <library folder> --blender <blender.exe> --addons <folder with addons/io_scene_nifly> 
python project.py <project folder> <site folder> <library folder> --godot <godot console exe> --terrain3d <addons/terrain_3d> --after <after-export.json>
godot --editor --path <project folder>
```

`after-export.json` is a list of commands (each a list of arguments), such as `plain.py` and then
`../sites/plugin.py`. The library and the project hold game data and stay out of the repo.

## Where hand work lives

In the site folder: `plan.json` (placed and removed objects) and `terrain_hand.bin` (sculpted heights). No
generator writes them. The Godot scene is rebuilt from the site folder by `headless/build.gd`, so it is
only rebuilt with `project.py --rebuild`, and you export first. A generator rule change can renumber generated objects, and then a removal hits another one.

## Checks

```
godot --headless --path <project> --script res://headless/check.gd     # round trip and timings
godot --path <project> --script res://headless/shot.gd -- <views.json> <out folder>
```

## Not done

- Placed enemies are leveled actors (raider, gunner, ghoul, synth) with no packages of their own.
- Navmesh (`../sites/navmesh_site.py`) has no cover edges or preferred paths.
- The editor shows no grass; the game grows it. Plants show without the site's material swaps.
- A plugin lists a DLC as a master only when a piece from it is placed. Material swaps of a base are not shown.
