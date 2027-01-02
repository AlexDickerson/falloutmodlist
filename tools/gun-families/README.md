# Gun families

`build.py` sorts every gun in the live plugins into a family (bolt, semi, assault, smg, shotgun, lmg, pistol) and writes `IronMan_GunFamilies.txt`, which our script extender plugins read.

Run it again after adding or removing gun mods, with copies of the plugins and a `plugins.txt` in one folder:

```
python build.py <plugins folder> <game Data folder> ../outfits ../../f4se/plugins/gunplay/bullet-time/data/GunFamilies/F4SE/Plugins/IronMan_GunFamilies.txt
```

It prints the guns left without a family: energy weapons, launchers, miniguns and test items. To move a gun, add its name to `EXCEPTIONS` in the script rather than editing the text file, or the next run undoes it.
