# Pip-Boy off the arm

The Pip-Boy shows on the arm only while its menu is in use: the Engine Fixes switch `bHidePipboy`. It stays equipped.

Removing its model with a plugin was tried and dropped: the normal Pip-Boy screen is part of the model.

## The sleeve

Many first person outfits end the left sleeve short of the wrist, which the Pip-Boy hid.

    python sleeve.py <game Data> --out <folder>

- Fixes the male army fatigues in first person (also under the combat suit): the right sleeve is mirrored onto the left and the cuff under the Pip-Boy is hidden. The female fatigues have a full left arm.
- It writes a loose mesh made from the game's own file, so the output stays out of this repo.
- `python sleeve_third.py <game Data> --out <folder>` does the same for the fatigues in third person (`FatiguesM.nif`, which NPCs wear too).
- About 30 other base game outfits have the same short sleeve (coats, suits, jackets). They are not fixed yet.
