# No Pip-Boy

Takes the Pip-Boy off the player's model. The plugin below is replaced by the Engine Fixes switch `bHidePipboy`: with the model removed the menu needs Baka Fullscreen Pip-Boy, which locked the player in when opened from our inventory (2026-12-28). `sleeve.py` is still needed.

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

## Tested in game (2026-12-28)

- Passed: first person with fatigues and the combat suit (hip, aimed, reload), no model in third person with the item still equipped, our panel and holotape playback, the Pip-Boy light, the full screen menu with Baka.
- Without Baka the real menu shows only the left sleeve.
- Not tested: closing the Pip-Boy with a key, an older save, tabs inside the Baka menu, the combat suit in third person.
- In third person the fatigues' left sleeve is still rolled up.
