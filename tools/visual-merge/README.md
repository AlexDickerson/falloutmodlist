# Visual merge

Moves the records of the hair, face, lighting, blood, landscape texture and replacer mods into one plugin, `IronManVisuals.esp`, and their small archives into the two that load with it. Everything works as before: it takes each new record, and each changed record that the game really uses. Built on the tools of [gun-merge](../gun-merge) and [archive-conflicts](../archive-conflicts).

```
python ../gun-merge/survey.py <plugin snapshot> <profile> <work>/survey.json
python merge.py <plugin snapshot> <profile> <work>/survey.json ids.json <build> visuals.txt CBBE.esp
python check.py <plugin snapshot> <profile> <work>/survey.json <build> visuals.txt
python archives.py plan <MO2 folder> <profile> <game Data folder> <work>/arc visuals.txt CBBE.esp
python archives.py build <work>/arc <build>
python archives.py check <work>/arc <build>
python names.py gather <MO2 folder> <profile> <build> <work>/names-in
python names.py remap <work>/names-in <build> <work>/names-out
python trial.py <MO2 folder> <profile> <work> <build> <ready>
python xcheck.py before; python xcheck.py after      # xEdit's own error check, needs a heavy slot
python install_trial.py <MO2 folder> <ready>         # adds two mods and a profile, changes nothing else
python install.py <MO2 folder> <sources folder> <backup folder>        # preview; --do installs in New Features and AI Tests
```

`visuals.txt` lists the merged plugins. To find out whether any file of the list changes, compare the profiles with archive-conflicts.

- New records get numbers from 400000, clear of `IronManGuns.esp`, so that the plugins can be combined later. `ids.json` keeps them the same from one build to the next: never edit or delete it.
- The big archives (the `Assets` ones, Halfface, the face data) keep their files and load from the INI under short names, because one INI line holds 1,023 characters. INI archives load before the DLCs' and every plugin's, so 37 of their files would lose: those are copied into our own archives.
- LooksMenu reads skins and tints from a folder named after the plugin, so HiPoly Faces' files move to `IronManVisuals.esp` with new numbers.

## Not in it

- True Storms and its lighting patch: scripts, and a menu that names its plugin. Next step.
- `ALR.esp`: its DLL looks the plugin up by name.
- Face Fixes, Nice Bush, BNS Trees, Better Landscape Grass, Protectron pods, No Industrial Smoke, Goodneighbor View, the Diamond City mods and the Particle Patch change world cells. They come last.
- The reanimation mods and the Gauss rifle retexture change guns and belong to those.
