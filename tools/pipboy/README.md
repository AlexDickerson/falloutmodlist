# Pip-Boy off the arm

The Pip-Boy shows on the arm only while its menu is in use: the Engine Fixes switch `bHidePipboy`. It stays equipped.

Removing its model with a plugin was tried and dropped: the normal Pip-Boy screen is part of the model.

## The sleeve

Many first person outfits end the left sleeve short of the wrist, which the Pip-Boy hid.

    python sleeve.py <game Data> --out <folder>

- Fixes the male army fatigues in first person (also under the combat suit): the right sleeve is mirrored onto the left and the cuff under the Pip-Boy is hidden. The female fatigues have a full left arm.
- It writes a loose mesh made from the game's own file, so the output stays out of this repo.
- `python sleeve_third.py <game Data> --out <folder>` does the same for the fatigues in third person (`FatiguesM.nif`, which NPCs wear too).
- The other outfits with a short left sleeve: see below.

## The other outfits

[outfits](outfits) finds every outfit that can show up in the list and gives the left arm of its first person mesh the right arm's sleeve. Set `SLEEVES_WORK` (a folder for lists and results), `SLEEVES_PLUGINS` (a copy of the list's plugins with `plugins.txt` and `manifest.tsv`) and `SLEEVES_DOWNLOADS`, then run in this order:

    survey.py, measure.py, build.py, third.py, modlist.py, archives.py, unpack.py, measuremods.py, buildmods.py, bindcheck.py

- The meshes land in `SLEEVES_WORK/ready` and stay out of this repo.
- Mod meshes come from the downloaded archives, never from the installed mods. An installed option or BodySlide build can differ from the download.
- A mod mesh may keep its vertices in a shifted space. A bone taken over from a base game mesh has to follow it, or the arm flies off.
- Left alone: outfits that are one-sided on purpose (armour on one arm, a cybernetic arm, the heavy and medium raider armour). A watch or bandage stays on its wrist.

Third person, after the run above: `measurethird.py`, then `buildthird.py`. The meshes land in `SLEEVES_WORK/ready-third`. A body mesh has seven segments, the right arm in segment 2 and the left one in segment 4, and the left one becomes the right one mirrored. Armour that is one-sided on purpose is skipped there too.

Where the installed mesh differs from the source (CBBE's body, or a mod that edits the arms), copy the winning files to `SLEEVES_WORK/installed/Meshes` and run `installed.py`. It starts from those files, so their edits are kept. The `CBBE` shape is skin: counted as clothing it hides a short sleeve from the measure.
