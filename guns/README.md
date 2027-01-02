# The merged guns

`IronManGuns.esp` holds every gun the list takes from gun mods: 561 guns in one plugin instead of 236. Made by [tools/gun-merge](../tools/gun-merge). It holds records only and needs the original mods for their models, textures, sounds and animations.

The small `.esp` files are empty. The game loads an archive only when a plugin of the same name is on, so each of them stands in for a gun mod's plugin, or one of our own, that still has an archive.

`sources.tsv` says which plugin each block of numbers comes from. The last three digits of a number never changed.

This is the folder Wabbajack takes the files from. In Mod Organizer they are the mod `Iron Man - Guns`.
