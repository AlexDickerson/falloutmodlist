# Attachment pass (IronManAttachments.esp)

One receiver per fire mode, and no camos, charms, reticles, settings, perk or ammo parts, color duplicates or caliber conversions at the workbench or in loot. The records of removed parts stay, because saves and default builds refer to them.

## Rebuild
Needed after any change to a gun mod, AttachmentBalance, IronManWeaponNames, IronManRecipes, IronManLoadouts or WeaponBalance.

1. Refresh `../slim` (OMOD, WEAP, KYWD, COBJ, LVLI, MISC, INNR, CONT, NPC_, FLST and AMMO records from the live-plugin snapshot) and `../str` (string tables), and delete `db.pkl`.
2. `python3 final.py` writes `IronManAttachments.esp`. `ids.json` keeps form IDs the same between builds, and `roles.json` keeps each re-used part on the fire mode it had, because saves and spawned guns hold those parts. Never delete either once the plugin has been installed.
3. `python3 verify.py` rereads the file and lists any gun whose modes differ from `gun-modes.tsv`. `chk5.py` compares every gun build's round and fire mode before and after.
4. `python3 rlist.py` writes the removal list.

## Files
- `ap.py`, `fit.py`: load records, work out which part fits which gun.
- `cls.py`, `cat.py`: put each part in a group.
- `m1.py`, `m2.py`, `plan1.py`, `plan2.py`: fire modes, conversions, and which receiver stands for each mode.
- `build3.py`, `final.py`: write the plugin.

## Traps
- Auto parts re-used as "Semi" are still on SelectFire's old list (form list 801). That list must go in the same install, or those guns keep switching.
- A light plugin: own IDs must stay below 0x1000.
- Recipes are retired with an empty created-object field, as in IronManRecipes.esp.
- `chk6.py` checks that every part that keeps its model also keeps its own zoom data, camera offsets and animation keywords, and that no part gains a legendary or "featured item" keyword. The only expected line is the G11 burst selector, whose burst is now done by Select Fire.
- `gun-modes.tsv`: fire modes per gun, the burst length and the source for it. A gun gets a burst when a source gives one for it or its family. A 2-round receiver carries SelectFire.esp 000812 next to 000803, so it needs Select Fire 0.7.0. The Beretta 93R is handled in `plan2.py` and `final.py`: its standard receiver, which every 93R comes with, becomes the burst one, and Semi is a new part. Both, and the Auto-9's, set 0.2 seconds between shots, because the guns' own 0.55 and 0.4 were meant for a burst per pull. AEK-973 is handled in `plan2.py`, because it fires bursts by animation.
- `modes.py` lists every gun that offers fewer fire modes than `gun-modes.tsv` asks for. Eleven are expected: ones whose barrel, magazine or body sets full auto, ones with no automatic part, and the AEK-973.
- `animations/fix.py` makes the Beretta 93R's single-shot animations fire once instead of three times (in third person not at all, because the body's animation fires there), and its automatic ones as fast as the author's burst. It needs numpy and the original files from "Assets - Dak", which must not go in this repo. The Auto-9 shares them, so `final.py` gives its receiver a Select Fire burst: the plugin and the animations go in together.
- `automatic_guns.py` lists the guns that can fire automatically for Item Card Info, whose card then always shows that rate. Run it after a build that gives or takes automatic parts.
