# Gun merge

Moves the guns of many gun mods into one plugin, `IronManGuns.esp`, with every record in its final version: our balance, names, attachments and sights are folded in.

Only what a gun needs to load, show, move and sound right comes over: the weapon, the attachments that can be had, their models, material swaps, sounds, keywords and animation data. Left behind are scripts, quests, notes, terminals, loot lists, containers, enchantments, authors' descriptions, and all world and cell edits. The build stops if one of those types turns up in the merged plugin.

## Use

Work on copies of the plugins, never on the live folder.

```
bash make.sh <plugin snapshot> <profile> <work folder>
python xcheck.py before <work folder>      # xEdit's own error check, needs a heavy slot
python xcheck.py after <work folder>
cd tools && python lists.py gather <MO2 folder> <profile> <work folder>/trial <work folder>/lists-in
python lists.py remap <work folder>/lists-in <work folder>/trial <work folder>/lists-out
```

`make.sh` names the guns. On the PC the Python scripts lie in a `tools` folder beside it and `xcheck.py`, and `CheckErrors.pas` in `xedit\Edit Scripts`.

- `survey.py`: which plugin comes from which mod.
- `links.py`: where each record type can hold a link. A type it doesn't know is never rewritten; the build reports it.
- `select_records.py`: picks the records. `build.py`: writes the merged plugin and a changed copy of each plugin that used the guns.
- `verify.py`: compares every record before and after, and looks for links the build missed.
- `package.py`: adds empty plugins that only load archives, a test room box and the plugin lists of a trial profile.
- `lists.py`: renumbers the text lists of our DLLs.
- `ids-trial.json`: keeps the numbers the same from one build to the next. Never edit or delete it: saves and text lists depend on them.

## Things to know

- An archive loads only when a plugin of the same name does. A mod with its own archive keeps an empty plugin of that name, or its archive has to be repacked.
- Merged IDs are a block of 4096 per source, then the old last three digits.
- The merged plugin loads before the first of our plugins that uses it. `SelectFire.esp` has to move up in front of it.
- "(personal)" and "(dev only)" mods never decide what goes into the merged plugin.

## What is public

The merged gun plugins are published here by decision of the list's owner, and Wabbajack takes them from GitHub. That covers the plugins only. Models, textures, sounds, animations, scripts and archives stay with the mods they come from.
