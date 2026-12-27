# Remington 870 patch

Puts [Chrislor2882's Remington 870](https://www.nexusmods.com/fallout4/mods/71711) in place of the three older 870s, which stay installed for their parts and records.

```
python -I build.py --mod <folder with Remington870.esp> --live <live-plugin snapshot with loadorder.txt> --out <folder>
```

| Plugin | What it does | Load |
|---|---|---|
| `IronManRemington870.esp` | No damage on the gun (the ammo has it), one receiver, buckshot and slug only, no damage slot, camos, reticles or color copies, names, four spawn builds, no injection quest | after `Remington870.esp` and `WeaponBalance.esp` |
| `IronManRemington870Loadouts.esp` | The lists of `IronManLoadouts.esp` that held an older 870, holding this one with the same odds | after `IronManLoadouts.esp`; build again when that changes |
| `IronManRemington870Uniques.esp` | Unfinished Business on the new gun | after every plugin that changes guns |

`Remington870.esp` itself goes before `CWHuntingShotgun.esp`, because the plugins list their masters in that order. Leave the mod's `BCR` folder out: HaBCR finds the gun by its reload animation.

The other five uniques of the older 870s stay on their old guns: their looks are material swaps made for the old models.
