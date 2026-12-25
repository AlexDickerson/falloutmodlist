# Missing file and broken link scan (ALE-135)
Read-only on the modlist and game folders. Python 3, no extra packages. Takes about 11 seconds on the PC.

    python -B scan.py --mo2 "<MO2 folder>" --data "<game Data folder>" --out <results folder>

Run it in Windows on the PC, with the game closed and no install or compile going. Don't run it through Claude's
folder access: that left plugin files locked and blocked an install.

Results:
- `problems.tsv`: one row per fault. "in game" says whether the item can turn up in play (yes), only by crafting (craft), or not that we can see (blank)
- `changes.tsv`: new and fixed since the last scan into the same folder
- `hidden.tsv`: files hidden in MO2 that nothing loaded replaces. Check it after every archive merge
- `archives.tsv`: BA2s the game won't load
- `builtin.tsv`: links below 000800, which the game program defines
- `records.jsonl.gz`, `files.txt.gz`: every record and file seen, for later lookups
- `summary.json`

What it follows: winning records -> models, sounds, textures, scripts, animation folders -> materials and textures
named inside the models -> textures named inside the materials. "Same in the base game" means Bethesda's record has the same fault.

What it can't see: conditions and package data, animation text data (animtextdata), face files, files present but wrong,
records in types missing from LINKS in scan.py, and anything a script or DLL opens by name at run time.

## Copying files to the path a mod expects
`copies.tsv` lists files that exist under a different name or folder than the mod asks for. `copy_missing.py` builds a
small mod from it, writing only into `--out`, and skips anything a mod update has since fixed:

    python -B copy_missing.py --mo2 "<MO2 folder>" --data "<game Data folder>" --out <new folder>

`--list <file>` copies from another list in the same folder, for example to look at files without installing them.

The output is other authors' files, so don't commit it.

## Parts that can't attach
`parts.py` checks whether each part in a gun's built-in builds has a point to plug into. Builds that pick parts at random
or sit on another build are expanded first. Robot and turret guns still give false alarms. A part that needs a point no
other part offers doesn't show in game: read those rows one by one, `default` builds first.

    python -B parts.py --mo2 "<MO2 folder>" --data "<game Data folder>" --out <folder>

If the model only has the wrong name for the point, `rename_point.py` writes a corrected copy. The pistol grips of the
Zenit AK-74M and AKM needed this (`C-Pistolgrip` to `C-AKPistolgrip`). The copies go in Missing File Fixes, not in this repo:

    python -B rename_point.py <model.nif> <C-Old> <C-New> <out.nif>

## Built-in builds without a receiver
`builds.py` lists guns whose built-in parts have no slot to go in, for example because the receiver is left out. Those
guns show only a loose part or nothing. It reads plugins only, so run it on copies:

    python -B builds.py --plugins "<copies, with plugins.txt and loadorder.txt>" --base "<folder with the base game .esm files>" --out <folder>

Rows with `default` 1 are the ones a gun gets by default. Robot guns and `AAA_StandardGun` are normal to see here.

`fix_receivers.py <WeaponBalance.esp> <output .esp>` adds the missing receiver to 11 named guns and the right grip to one.
Run it again on any WeaponBalance.esp rebuilt without that fix; it stops if a receiver is already there.

`esp.py` is a copy of the one in `tools/gear-test-cell`, so this folder can be copied to the PC on its own.
