# Worn Preview

Development only for now. In the container screen, selecting any armor or clothing shows it on a copy of your character instead of the item's own preview model.

The copy keeps the gear you wear, minus whatever shares a body slot with the selected item, as if you had equipped it. Nothing is equipped and your character isn't touched.

Vendors, the Pip-Boy, workbenches, weapons and other items keep their normal previews.

## What to look for

1. Open a container with clothing in it and select a piece. Your character should appear in the preview wearing it, facing you.
2. Select other pieces, go back to the first one, and turn the model with the mouse.
3. Close the container and check your character in third person: nothing about them should have changed.
4. Do this once in first person and once in third person.

`WornPreview.log` in the F4SE log folder records each step of the copy. If the game crashes, the last line says how far it got.

`Data\F4SE\Plugins\WornPreview.ini` sets the direction the body faces and how much of the screen height it takes. It is read at each preview, so it can be tuned with the game running.

## How it works

`Inventory3DManager` loads the selected item's model, then passes it to one function (Address Library 1006347) that places, lights and shows it. The plugin replaces the two calls to that function and swaps the model for a copy of the player's third-person body.

`NiObject::Clone` already re-points a skinned mesh at the copied skeleton, flattened bone tree included. The plugin checks every mesh afterwards and re-points what was missed. If a mesh still depends on the player's own skeleton, it keeps the game's preview.

Physics, animation controllers, extra data such as cloth, and the face animation link are taken off the body while it is copied and put back at once, so the copy has none of them.

The item is then put on the copy. The plugin works out what each body slot would hold, hides the parts that would come off, loads the models that would come on (bare skin included), applies the item's paint and color, and binds the meshes to the copied skeleton by bone name. The game's own code then hides the segments of each mesh that other parts cover.

Not covered: models without a skin (left out and logged), the face-shaped versions of masks, body weight on newly loaded parts, and power armor. While you are in power armor the game's own previews show.

All addresses and offsets come from a disassembly of 1.10.163. Needs Address Library for F4SE Plugins.
