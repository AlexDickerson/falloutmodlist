# Worn Preview

Development only for now. In the container screen, selecting any armor or clothing shows it on a copy of your character instead of the item's own preview model.

The copy has your face and skin, stands still like a mannequin whatever your character is doing, and wears only the selected item. Pieces that leave the body uncovered, such as a chest plate, go over the clothes you wear. Hats, helmets and masks show on the head alone. Your weapons, Pip-Boy and other gear are left out. Nothing is equipped and your character isn't touched.

The armor workbench shows the copy too, if Field Inventory is installed. Its page gives the copy its place there (`src/GameGun.cpp` in that plugin).

Vendors, the Pip-Boy, other workbenches, weapons and other items keep their normal previews.

## What to look for

1. Open a container with clothing in it and select a piece. Your character should appear in the preview wearing it, facing you.
2. Select other pieces, go back to the first one, and drag the body with the left mouse button to turn it.
3. Close the container and check your character in third person: nothing about them should have changed.
4. Do this once in first person and once in third person.

`WornPreview.log` in the F4SE log folder records each step of the copy. If the game crashes, the last line says how far it got.

`Data\F4SE\Plugins\WornPreview.ini` sets the direction the body faces, how much of the screen height it takes, its pose, how fast the mouse turns it, and whether it turns by itself. It is read at each preview, so it can be tuned with the game running.

## How it works

`Inventory3DManager` loads the selected item's model, then passes it to one function (Address Library 1006347) that places, lights and shows it. The plugin replaces the two calls to that function and swaps the model for a copy of the player's third-person body.

The copy starts as the skeleton in the race's skeleton file. The face, hair and beard are copied mesh by mesh from the player and bound to the new skeleton by bone name.

The player's own body is only read. The game animates it on other threads while the copy is made. Up to 0.7.2 the plugin cloned the whole body and took parts off it for that moment, and the game crashed in two ways: a prop (the armor bench's hammer or sewing kit) appeared on a hand in the middle of the clone, or the face animation looked for data that was off.

The plugin works out what each body slot holds, loads the models (bare skin and the item's attachments included), applies the paint and color, and binds the meshes to the skeleton by bone name. The pose is the one in the skeleton file, with the arms lowered.

The container preview uses the game's forward lighting shader, which sorts meshes into kinds by their material flags and skips a kind it has no compiled shader for. Skin, faces, hair and glowing materials never showed up there. The plugin turns these into plain materials on shader properties of the copy's own, so they keep their textures but lose the skin or hair tint and the glow. If a kind still has no shader, it drops further options (anisotropy, reflections, palette color, vertex colors) until there is one. The log names every mesh with its kind before and after, and says whether the game has a shader for it.

The game widens or narrows each mesh on its own: by the character's body weight, and by a list that some clothes carry for everything worn over them. The plugin gives every mesh of the copy the same widths (from 0.7.4; before, armor plates could sink into the clothes under them).

Cloth has bones of its own that only the game's physics move, so these stay fixed to the closest bone of the torso. The game's own code then hides the segments of each mesh that other parts cover.

The container screen turns its previews slowly. The plugin skips that for the copy, unless `bAutoRotate` is 1, and turns the copy in the same place while the mouse drags it.

Not covered: models without a skin (left out and logged), the face-shaped versions of masks, and power armor. While you are in power armor the game's own previews show.

All addresses and offsets come from a disassembly of 1.10.163. Needs Address Library for F4SE Plugins.
