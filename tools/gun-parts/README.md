# Gun parts

`build.py` writes `IronMan_GunParts.txt`, the list of muzzle devices and barrel lengths that [Muzzle Flash](../../f4se/plugins/visuals/muzzle-flash) and other plugins read through [GunParts.h](../../f4se/shared/GunParts.h).

```
python build.py <muzzle-class.tsv> <barrel-lengths.tsv> ../../f4se/plugins/visuals/muzzle-flash/data/GunParts/F4SE/Plugins/IronMan_GunParts.txt
```

The two tables come from the survey of gun sounds: devices sorted by part name, barrels measured from the models. Correct a part there and run this again, also after adding a gun mod. The usual length for a round is the middle of the default barrels of all guns that use it.
