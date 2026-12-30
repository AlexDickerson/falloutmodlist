# World Colors

Tones down textures whose colors stand out too much, such as shipping containers and some high-rises. It changes the pixels in memory while a texture loads, so it works on whichever mod's texture wins and no edited textures are shipped.

`F4SE/Plugins/WorldColors.txt` lists what to change. Changes to it count from the next start of the game.

```
60 | setdressing\boxcar\*
40 | terrain\commonwealth\objects\atlas.dds | 0 1792 4096 512
```

- **Percent:** how much of the color stays. 100 changes nothing, 0 is grey.
- **Path:** below `Data\Textures`. `\*` at the end stands for all files of that folder, not of the folders in it.
- **Area,** optional: left edge, top edge, width and height in pixels at the texture's full size. For palettes and for the big shared texture of distant buildings.
- If several lines fit a texture, all of them apply, one after the other.
- `log all` on a line of its own writes every other texture to the log too, with its name if it has one.

`WorldColors.log` lists the textures it changed and the time each took.

## How it works

Compressed textures (BC1, BC2, BC3, BC7) store a few end colors per block and mix the rest from them. Lowering the saturation is linear, so changing the end colors changes the block, without unpacking it. A rare kind of BC7 block (with rotated channels) is packed again. Cubemaps, normal maps and texture arrays are left alone.

The hooks (1.10.163, read from the exe): #415185 makes every ordinary texture, both when it first loads and when it gets more or less detail. It calls #31263 to find each level of detail in the buffer, which belongs to that load and is freed afterwards. Three functions of the resource manager (#187043, slots 26, 28 and 37) say which texture it is.

Most textures come from archives and have no name in memory (78% in the first test). When the game creates such a texture (slot 27), it passes the entry from the archive, which starts with checksums of the file name and the folder. So the list is matched by these checksums, for all textures.

It doesn't touch the calls that Engine Fixes hooks for its `bTextureUploads`.

## Tested in the game

0.2.0 in test copies, December 30, 2026: containers, crates, boxcars, trailers and high-rises change, near and far, without a crash. On the same trip, both without and with the plugin ran at 60 fps with one hitch over 80 ms each. It worked 1.1 s in all over 14 minutes, at most 21 ms per texture, on the loading threads. One pair of runs is too few to rule out slightly more frames of 40 to 80 ms.
