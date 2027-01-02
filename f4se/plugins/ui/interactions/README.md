# Interactions

Replaces Alternative Activation Prompts, Dynamic Activation Key and Hit Those Objects, and with them Hydra and Garden of Eden. Written from what those mods do, without their code or files.

**A second choice next to the game's prompt:**

| Prompt | On |
| --- | --- |
| Equip | Weapons and armor lying around, and the selected row of a container, body or ash pile. Food and chems in a list are eaten or used |
| Eat, Drink, Use | Food, drinks, chems and plants |
| Take | Books and notes, without reading them. Notes that belong to a quest keep only the game's prompt, because quests wait for them to be read |
| Fill bottle | Water and fountains, while you carry an empty bottle. This is the game's own prompt from survival mode |
| Trade, Inventory | Merchants; companions and settlers. Someone who is both shows only Trade, because the game shows neither prompt when both apply |

**Hits on things:**

- Junk of only glass or ceramic, and drinks in bottles, shatter. This goes by components and models, so things from mods count too.
- Fuel cans and nitrogen dispensers burst with one of the game's own explosions.
- A laser switches a radio on and off.
- If the player did it, enemies who hear it look at that place. The game keeps one noise per person, so a shot that was louder than the crash stays the noise they hear, and gives away the shooter. That needs Gun Noise; without it the crash always counts.

Each has a switch in MCM, kept in `Data\MCM\Settings\Interactions.ini`.

Left out: Take all, Fill all bottles, lock and unlock, pet and push, armed mines, mirelurk eggs, and the shards the glass would throw.

## How it works

Checked in a disassembly of 1.10.163 and in test games. Not confirmed: that a radio really goes silent after a laser hit, and that enemies walk to a crash (the log shows both being asked for).

- `IronManInteractions.esp` holds one hidden perk with an "add activate choice" entry per prompt, made by [tools/interactions/build.py](../../../../tools/interactions/build.py). The plugin gives it to the player.
- The condition check of perk entries (slot 0 of `BGSEntryPointPerkEntry`) also asks the plugin what kind of thing the target is.
- A press arrives as `TESPerkEntryRunEvent`, so there are no scripts.
- For a list, the plugin calls the function behind the game's own Transfer button (ID 1401485), which also handles theft, and then equips what arrived.
- Hits arrive as `TESHitEvent`.

In-game checks: `tools/game-checks/extra/interactions.py`. The prompts need real key presses, so those were checked by hand.

`Interactions.log` has a line for each press and each hit.
