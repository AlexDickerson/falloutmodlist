# Remington 870 patch

Puts [Chrislor2882's Remington 870](https://www.nexusmods.com/fallout4/mods/71711) in place of the three older 870s (Commonwealth Weaponry's Hunting Shotgun, Painter2099's Hunting Shotgun and Dak's Police Shotgun), which leave the list with their six uniques.

```
python -I build.py --mod <folder with Remington870.esp> --live <live-plugin snapshot> --out <folder>
```

`IronManRemington870.esp`: no damage on the gun (the ammo has it), one receiver, buckshot and slug only, no damage slot, camos, reticles or color copies, names, four spawn builds, no injection quest. Its masters are `Remington870.esp` and `WeaponBalance.esp`; load it after both. The slug part and recipe are copied from the Toz Mini Rhino's, so the snapshot needs `AttachmentBalance.esp` and `CWShotgunRevolver.esp`.

Loot comes from `enemy-loadouts`, where the gun has three entries in the common shotgun pool, one for each gun it replaces.

Leave the mod's `BCR` folder out: HaBCR finds the gun by its reload animation. Its optional file 281545 ("Alt 5 rounds reload anims") goes in as a loose file, for the empty reload.
