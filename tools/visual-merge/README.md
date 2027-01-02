# Visual merge

Moves the records of the hair and beard mods and of the texture and mesh replacers into one plugin, `IronManVisuals.esp`, and their small archives into the two that load with it. Everything works as before: it takes each new record, and each changed record that the game really uses. Built on the tools of [gun-merge](../gun-merge) and [archive-conflicts](../archive-conflicts).

```
python ../gun-merge/survey.py <plugin snapshot> <profile> <work>/survey.json
python merge.py <plugin snapshot> <profile> <work>/survey.json ids.json <build> visuals.txt CBBE.esp
python check.py <plugin snapshot> <profile> <work>/survey.json <build> visuals.txt
python archives.py plan <MO2 folder> <profile> <game Data folder> <work>/arc visuals.txt CBBE.esp
python archives.py build <work>/arc <build>
python archives.py check <work>/arc <build>
python names.py gather <MO2 folder> <profile> <build> <work>/names-in
python names.py remap <work>/names-in <build> <work>/names-out
python xcheck.py before; python xcheck.py after      # xEdit's own error check, needs a heavy slot
```

`visuals.txt` lists the merged plugins. To find out whether any file of the list changes, compare the profiles with archive-conflicts.

- New records get numbers from 400000, clear of `IronManGuns.esp`, so that the plugins can be combined later. `ids.json` keeps them the same from one build to the next: never edit or delete it.
- The big archives (the `Assets` ones, Halfface, the face data) keep their files and load from the INI under short names, because one INI line holds 1,023 characters. INI archives load before the DLCs' and every plugin's, so 37 of their files would lose: those are copied into our own archives.

## Adding or taking out a mod later

- To add plugins, name `IronManVisuals.esp` itself in the list given to `merge.py`, with the plugins to add. Numbers that exist stay the same.
- To take one out, merge again without it. Its numbers in `ids.json` stay reserved.
- `relink.py` rewrites our plugins that depend on a merged one, and with `--back` gives them their old masters again. It stops on a number that looks like a link in a place it doesn't know.
- Edit the live plugin and mod lists in place. Prepared copies drop what another install added meanwhile.

## Not in it

Only texture and mesh replacers go in, as Alex decided on 2 January 2027. More complex mods stay separate:

- True Storms, Lightweight Lighting, HiPoly Faces, Enhanced Blood, LooksMenu and BNS Landscape. They were in for a few hours and came out again.
- `ALR.esp`: its DLL looks the plugin up by name.
- Face Fixes, Nice Bush, BNS Trees, Better Landscape Grass, Protectron pods, No Industrial Smoke, Goodneighbor View, the Diamond City mods and the Particle Patch: they change world cells.
- The reanimation mods and the Gauss rifle retexture change guns and belong to those.
