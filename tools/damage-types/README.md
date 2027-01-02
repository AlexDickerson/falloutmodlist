# Damage types

Builds `IronManDamageTypes.esp`, which makes flamers deal fire, cryo weapons cryo, and Tesla weapons and pulse grenades electric damage. In the base game they all deal energy. It also gives hazmat suits and heavy flamer armor a fire rating. No damage number changes.

The game has these damage types already, with a resistance for each. [Damage Threshold](../../f4se/plugins/gunplay/damage-threshold) uses the energy rating where armor has none of its own.

- `targets.tsv` lists every record: what it becomes, the plugin it must be copied from, and its name.
- `Iron Man Damage Types.pas` is the xEdit script. It stops if a record now comes from another plugin.
- `check.py` compares the result with the source records, field by field.

The three player guns that `WeaponBalance.esp` holds (two flamer rifles and the Tesla Rifle) get their type there.

## Rebuild

Needed when a plugin in the `built from` column changes one of these records. Load it after all of them. It needs `ClaudeMasters.pas` from `Stream Work\_tools` next to the script, and all three files in xEdit's own `Edit Scripts` folder, where the plugin and `report.txt` appear too. Run it with `Run-xEdit.ps1`.
