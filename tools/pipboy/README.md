# No Pip-Boy

Takes the Pip-Boy off the player's model. Not tested in game.

## The model

    python make.py <game Data>/Fallout4.esm --out <folder>

- Builds `IronManNoPipboy.esp` (light). It overrides one record, the armor addon `PipboyAA` (0001ED3D), and drops its first and third person models.
- The Pip-Boy item stays equipped, so whatever asks for it keeps working. Untick the plugin to get the model back.
- No mod plugin or DLC overrides that record (checked 2026-12-28).

## The sleeve

    python sleeve.py <game Data> --out <folder>

- Many first person outfits end the left sleeve short of the wrist, which the Pip-Boy hid. This fixes the male army fatigues (also under the combat suit): the right sleeve is mirrored onto the left and the cuff under the Pip-Boy is hidden. The female fatigues have a full left arm.
- It writes a loose mesh made from the game's own file, so the output stays out of this repo.
- About 30 other base game outfits have the same short sleeve (coats, suits, jackets). They are not fixed yet.

## To check in game

- Wrist in first person with the fatigues and the combat suit, and whether a mod's own fatigues mesh wins over ours.
- The real Pip-Boy menu (perks, favorites, holotapes outside our panel): its screen is part of the first person model. Baka Fullscreen Pip-Boy is switched off in the list.
- The Pip-Boy light, and an existing save.
