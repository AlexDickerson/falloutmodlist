# The merged armor

`IronManArmor.esp` holds the armor and clothes the list takes from 75 armor mods, 1,047 pieces in all, with their attachments, and the five guns of one of them. Made by [tools/gun-merge](../tools/gun-merge) with `MERGE=armor`, and edited directly from now on. It holds records only and needs the original mods for their models, textures and sounds. Wabbajack takes the plugin from this folder. In Mod Organizer it is the mod `Iron Man - Armor`.

`sources.tsv` says which plugin and mod each block of numbers comes from. The last three digits of a number never changed.

Left behind on purpose, because how gear works is ours to design:

- The authors' enchantments and scripts, such as carry weight on backpacks, stealth fields and helmet gadgets. Gear you see through is the exception: night vision, thermal vision and dark lenses work as before.
- Descriptions, quests, people, leveled lists, outfits and changes to places.

Color and version names are ours, such as "Strigidae Suit (Brown)" ([names.md](names.md), made by `tools/gun-merge/names.py`). Effects such as night vision are not in the name.

Not in here: mods marked "(personal)", and mods that only change the game's own armor.
