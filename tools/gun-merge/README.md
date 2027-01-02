# Gun merge

Moves the guns of many gun mods into one plugin, `IronManGuns.esp`, with every record in its final version: our balance, names, attachments and sights are folded in.

Only what a gun needs to load, show, move and sound right comes over: the weapon, the attachments that can be had, their models, material swaps, sounds, keywords and animation data. Left behind are scripts, quests, notes, terminals, loot lists, containers, enchantments, authors' descriptions, and all world and cell edits. The build stops if one of those types turns up in the merged plugin.

## Use

Work on copies of the plugins, never on the live folder.

```
bash make.sh <plugin snapshot> <profile> <work folder>
python xcheck.py before <work folder>      # xEdit's own error check, needs a heavy slot
python xcheck.py after <work folder>
cd tools && python lists.py gather <MO2 folder> <profile> <work folder>/merge <work folder>/lists-in
python lists.py remap <work folder>/lists-in <work folder>/merge <work folder>/lists-out
python package.py <plugin snapshot> <profile> <work folder>/survey.json ../ids.json <work folder>/merge <work folder>/pack <work folder>/merge/archives.txt ../guns.txt
python repo.py <work folder>/merge --write
```

`guns.txt` lists the gun plugins. On the PC the Python scripts lie in a `tools` folder beside it and `xcheck.py`, and `CheckErrors.pas` in `xedit\Edit Scripts`.

- `survey.py`: which plugin comes from which mod.
- `links.py`: where each record type can hold a link. A type it doesn't know is never rewritten; the build reports it.
- `select_records.py`: picks the records. `build.py`: writes the merged plugin and a changed copy of each plugin that used the guns.
- `verify.py`: compares every record before and after, and looks for links the build missed.
- `package.py`: adds empty plugins that only load archives and the new plugin lists.
- `lists.py`: renumbers the text lists of our DLLs and compiled scripts, and finds the mods that still load their own archives.
- `ready.py`: sorts the result by the mod each file belongs to, with a list of what to replace and what to take out.
- `repo.py`: renumbers this repository's checks and lists.
- `ids.json`: keeps the numbers the same from one build to the next. Never edit or delete it: saves and text lists depend on them.

## Armor

The same tool merges the armor mods into `IronManArmor.esp`, with `MERGE=armor` in the environment for every script, a list of armor plugins in place of `guns.txt`, and an ID file of its own. `kind.py` holds what differs:

- It starts from every armor the player can have, plus hidden ones that one of our own plugins uses, and from the guns that one armor mod brings (`Tumba_Gunner_Collection.esp`).
- Armor models, footstep sets and whatever our own plugins point at (models of the modular suits, paints) come along too.
- Authors' enchantments and scripts stay behind, except for the gear you see through (`FUNCTIONS`), which keeps its effect, scripts and image filters. An armor whose enchantment is from the base game keeps it.
- Two mods have parts for the game's own gear (`GAME_GEAR`). All of those that can be had come along, and so does the attachment slot they need where none of our plugins adds it (`OVERRIDES`).
- The West Tek goggles switch their vision by script, so their scripts and the hidden quest that holds them stay. It is the only quest in the plugin.
- Authors' naming rules stay behind for guns. For armor, `names.py` rewrites them: short suffixes for color and version, such as "Strigidae Suit (Brown)", without prefixes for effects. It also renames different pieces that shared a name.
- New numbers start at 200000. Guns start at 001000 and the merged visual mods at 400000, so that the plugins can be combined later.

## Things to know

- An archive loads when a plugin of the same name does, or when the game's INI names it. `package.py` makes empty plugins for the first way; the list has since moved to the second, see [guns](../../guns).
- A gun mod with its own animation graph (`GunBehaviorHoneyBadger.hkx` and the like) ties its draw, aim and reload records (IDLE) to that graph by file name only. They must all come along, or the gun can't be drawn. `verify.py` counts them per graph.
- Merged IDs are a block of 4096 per source, then the old last three digits.
- The merged plugin loads before the first of our plugins that uses it. `SelectFire.esp` has to move up in front of it.
- A record type that `links.py` doesn't know blocks its plugin only if one of its numbers could point at a master whose place in the list changes.
- "(personal)" and "(dev only)" mods never decide what goes into the merged plugin.

## After the merge

`IronManGuns.esp` is now what we edit. Scripts that built our patches out of the separate gun plugins (`attachment-pass`, `new-guns`, `remington-870`, `thompson`, `night-vision`, `damage-types`, and the planning scripts of `shared-attachments`) describe how things came to be and don't run against the merged list. The same goes for the scripts that read the separate armor plugins (`armor-mods`, `outfits`, `suits`). To add a gun, put its plugin in `guns.txt` beside a snapshot that still has the old ones, or copy its records in with the same rules.

## What is public

The merged plugins are published in [guns](../../guns) and [armor](../../armor) by decision of the list's owner, and Wabbajack takes them from GitHub. That covers the plugins only. Models, textures, sounds, animations, scripts and archives stay with the mods they come from.
