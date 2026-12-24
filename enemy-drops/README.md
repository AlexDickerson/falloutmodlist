# Enemy drops page

Shows what each enemy type can drop in the live load order, with a calculated chance for each item and the leveled lists behind it.

Rebuild after any change to leveled lists, outfits, NPCs or guns (about 10 seconds, reads the modlist and never writes to it):

    python rebuild.py "<MO2 folder>" "<game Data folder>" "Simple Ammo Switch"

Then open `site/index.html`. `data.js` is generated and not tracked.

- `groups.json`: enemy types shown, as `[group, [[label, editor ID], ...]]`. Editor IDs can be an NPC, a leveled NPC list or a leveled item list.
- `extract.py`: reads the winning records, plus the lists that RobCo Patcher files change. `esp.py` is the plugin reader.
- `site/calc.js`: the chance calculation. Quest scripts that add to lists are applied here too.

Assumptions and what is left out are listed at the bottom of the page. Nothing here was measured in game.
