# The merged guns

`IronManGuns.esp` holds every gun the list takes from gun mods: 561 guns in one plugin instead of 236. Made by [tools/gun-merge](../tools/gun-merge), and edited directly since. It holds records only and needs the original mods for their models, textures, sounds and animations. Wabbajack takes the plugin from this folder. In Mod Organizer it is the mod `Iron Man - Guns`.

The gun mods themselves are no longer in Mod Organizer. What the game still needs from them lies in two mods of ours, and neither is in this repository, because the files belong to the gun mods' authors:

- `Iron Man - Gun Archives`: their archives, some under shorter names.
- `Iron Man - Gun Files`: their loose files, and a few files copied out of archives so that the same copy wins as before.

The unpacked mods are in `Gun Mod Sources`, beside the Mod Organizer folder and not inside it, because Wabbajack reads everything inside. Wabbajack doesn't need them: it compares files with the downloads folder, also inside archives. Keep each mod's download and its `.meta`.

- `gun-mods.tsv`: every gun mod with its Nexus numbers, download, plugins, and where its archives and loose files went.
- `sources.tsv`: which plugin each block of numbers comes from. The last three digits of a number never changed.
- `archives.ini`: the lines that make the game load the archives.

## Archives without plugins

The game loads the archives named in its INI, so they need no plugin of the same name. The lines go into `fallout4custom.ini` of every profile. As read from the game's code (1.10.163, `0xD3F290`):

- One line holds 1,023 characters. What goes beyond is cut off without a message. That is why some names are short.
- A line replaces the game's own, so the game's archives are repeated in it.
- `sResourceArchiveList` and `sResourceArchiveList2` are for general archives, `sResourceIndexFileList` and `sResourceArchive2List` for textures.
- These archives load before those of any plugin. Where both have a file, the plugin's wins.

To add a gun's archive, put it into `Iron Man - Gun Archives` and its name at the end of `sResourceArchiveList2` or `sResourceArchive2List`. Then compare the lists with [tools/archive-conflicts](../tools/archive-conflicts).

## Our own ammo

The guns fire our own rounds, from `IronManAmmo.esp` (light, the mod `Iron Man - Ammo`, loaded directly before `IronManGuns.esp`). That plugin holds the rounds, their projectiles and their leveled lists, and it is where ammo values are edited now. Munitions - An Ammo Expansion and Munitions - Advanced Calibers stay in the list for their art only: models, textures, sounds, material swaps and ammo box transforms.

`IronManAmmo.esp` is not in this repository: its records started as copies of Munitions' records. `IronManGuns.esp` here has it as a master.
