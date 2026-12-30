# Attachment names (IronManAttachmentNames.esp)

One naming scheme for every weapon mod and its loose item, without `[part type]` labels and with a fixed set of makers instead of real brands. The plugin holds the winning record of each renamed part and item with only its name changed.

## Scheme
`[length or round count] [model] kind (variant)`, as the base game does it: `30-Round M3 Polymer Magazine`, `EXPS3 Holographic Sight with G33`, `16.3" Rapid Fire Barrel`, `Laser On (Beam)`, `None`.

- Model names such as ACOG or EXPS3 stay, because they tell parts apart. Every real or invented brand is replaced by one of 18 makers, all but Norinco from a Fallout game: Colt, Winchester, HK, Glock, SIG, FN, Rheinmetall, S&W, Mauser, Rockwell, Browning, Walther, Beretta, Calico, Ruger, Steyr, West-Tek and Norinco (added by choice, for AK parts). Pancor is kept for the Jackhammer alone, which no mod here has. `brands.tsv` holds the mapping. Wattz stays where the mod had it. Those stand before the model, after a length or round count: `30-Round Colt STANAG Magazine`. A loose item leaves the maker out when the gun's name already has it.
- Colors go, unless nothing else differs. Mounts are `(Rail Mount)`, `(Gas Tube Mount)`, `(Side Mount)`, `(Riser)` and `(See-Through)`.
- Parts of one gun that only the maker told apart get a real difference from `plain.tsv`, else `(Type 1)`, `(Type 2)`, with the same number for a maker everywhere.
- Loose items are `<gun> <part>`, receivers `<gun> Receiver - Semi`. An item that several guns share has no gun name.
- Base game names stay, apart from `Mag` and `Rd`.

## Rules other plugins count on
- No name starts with a bracket: FallUI reads that as an icon tag.
- An empty place is `None` or starts with `No ` or `Without `. On points whose ID ends in `accessory`, lights, lasers, bipods and foregrips keep that word. Field Inventory reads both, and needs 0.10.0 or newer, which doesn't use the labels. `No Accessory` stays as it is for the same reason.

## Rebuild
Needed after any plugin that changes a weapon mod or its loose item, because this one carries copies of those records: AttachmentBalance, IronManWeaponNames, IronManAttachments, IronManSights, the IronManShared plugins or a gun mod. It loads after all of them.

```
python3 rebuild.py --root "<Stream Work>" --with "<a newer IronManSights.esp>"
```

It reads the plugins of the live-plugin snapshot (not IronManGunColors.esp, which holds copies of the new names), takes those given with `--with` in place of the snapshot's (a new plugin loads after IronManSharedAK.esp), builds, compares every record with the one it copies, and writes `Attachment Names/ready <MD5>` with the plugin and `built-from.txt`. If a check fails, it writes nothing. It takes half a minute, and doesn't touch the live list.

`names.py`, `build.py` and `check.py` are its steps. They also run by themselves in a folder set up as in [attachment-pass](../attachment-pass) (`ATTACHMENT_WORK`, by default `/root/w`), and only there do these work:

- `brands.py` and `sheet.py` write the tables: brands, products, and every part's old and new name.
- `sample.py` writes the list for the game check `extra/attachment_names.py`.

It needs 240 of at most 253 masters. Split it by record type if it outgrows that.

## Files
- `brands.tsv`: every maker, where it comes from, the pattern that finds it, and in the last column the name to show for it in front of the model. Empty means none. After a change, look at `plain.tsv` and the `(Type N)` numbers again.
- `overrides.tsv`, `fixes.tsv`, `plain.tsv`: names set by hand, corrections by pattern, and what to call parts that lost their only name.
- `norm.py`, `t1.py`: turn one old name into a new one. `record.py`: copies records.
- `muzzle.py`: what each muzzle and barrel part is, for the gun sounds.

## Gun names
`guns.tsv` lists every gun with its maker and new name (the Guns tab of the brand sheet, approved by Alex). `gunnames.py` writes `IronManGunNames.esp` (light), the winning record of each renamed gun with only its name changed, and `rebuild.py` puts it beside the parts plugin. Guns that Gear Test wins go into `IronManGunNamesGearTest.esp` instead (test only, after the main one, in and out with Gear Test), so the main plugin never needs a test plugin and nothing has to be rebuilt for a compile. Load both after every plugin that changes guns, and rebuild after any of them changes, or it undoes their change. Loose items of parts use the new gun names, so install both plugins together. Robot weapons that only have combination names are left alone.

## Descriptions

`--descriptions <verdicts.csv>` also swaps maker and product names in part descriptions, from the reviewed list (ALE-239).
The list quotes other authors' texts, so it stays on the PC. A row applies only where the winning text still matches its old text.
