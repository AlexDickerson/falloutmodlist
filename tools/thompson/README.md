# The Thompson (IronManThompsonDoI.esp)

The list's Thompson is [M1928A1 Thompson - Day of Infamy](https://www.nexusmods.com/fallout4/mods/44830) (noniac, version 1.2), in place of the base game's Submachine Gun and the replacer that dressed it (Nexus 42225). `build.py` brings it to the rules of [new-guns](../new-guns). No mod file or plugin goes in this repository.

```
python -I build.py <M1928A1.esp> <Fallout4.esm> <IronManAttachmentNames.esp in play> <output folder>
```

- Damage comes from the ammo. Value 100. Semi and full auto through Select Fire.
- One receiver, with nothing to choose. The M1919 and M1921 receivers, the ammo parts and the condition parts are retired; the author's two unique guns still carry theirs.
- No recipe for the gun or retired parts, no loot quest. Four spawn builds. Iron sights have no zoom.
- `LL_SubmachineGun`, the base game's own list, gives this gun.
- The plugin loads after `IronManAttachmentNames.esp` and `IronManGunNames.esp`: the first also overrides the gun's parts, and would undo the changes. Its names and descriptions are carried over.

`swap_loadouts.py` repoints a built `IronManLoadouts.esp` without rebuilding it, and `apply_lists.py` writes the gun text lists from the copies in play.

A few Thompsons placed by hand in the world (one in the base game, two in Far Harbor) stay the base game's gun.
