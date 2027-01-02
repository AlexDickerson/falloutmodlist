# Derived Stats

Ties more of the player's stats to SPECIAL. The base game gives action points to Agility alone.

| Stat | Gives | 1 | 5 | 10 |
| --- | --- | --- | --- | --- |
| Endurance | Maximum action points: 50 + 10 per point | 60 | 100 | 150 |
| Agility | Action points back per second: 1 + 1 per point (75% of that in combat) | 2 | 6 | 11 |
| Strength | Carry weight: 100 + 30 per point | 130 | 250 | 400 |
| Perception | How far away enemies show on the compass: 10 m per point | 10 m | 50 m | 100 m |
| Agility | Reload speed of ballistic guns: 5% per point | 80% | 100% | 125% |
| Intelligence | Reload speed of energy guns: 5% per point | 80% | 100% | 125% |

A new character starts with 33 points for all seven stats together, against 28 in the base game.

Sprinting costs 10 action points per second. Carry weight in the base game is 200 + 10 per point; here a ranged character has a reason to take more Strength than the gun needs. These are first drafts.

## Armor needs Endurance

Light armor needs Endurance 2, medium 4 and heavy 7. Each missing point takes 2 action points per second off the refill. At Agility 5, which gives 6 per second, one or two missing points make it slower, three stop it, and more drain you until nothing is left. Putting on armor that is too heavy shows a message.

How heavy it is goes by the armor rating, averaged over torso, arms and legs: 5 or more is light, 20 medium, 40 heavy. A heavy chest piece alone counts as light. Helmets and power armor don't count.

The item card shows the need through [Item Card Info](../../ui/item-card-info), which asks with [DerivedStatsAPI.h](include/DerivedStatsAPI.h).

Other parts of SPECIAL live in their own plugins: [weapon-strength](../../gunplay/weapon-strength) for handling guns and [critical-hits](../../gunplay/critical-hits) for Luck. Health comes from `IronManPlayerHealth.esp` and doesn't depend on Endurance.

## Settings

The Derived Stats page in MCM. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\DerivedStats.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\DerivedStats\settings.ini`.

The plugin writes these game settings after all ESPs have loaded, so what an ESP says about them has no effect: `uSPECIALPoints`, `fSprintActionPointsDrainMult`, `fSprintActionPointsEndBase`, `fSprintActionPointsEndMult`, `fPerceptionCompassBase` and `fPerceptionCompassMult`. The cost of sprinting therefore applies to everyone. Everything else is for the player only, also reload speed and armor.

## How it works

There are no scripts and no ESP. Checked in a disassembly of 1.10.163:

- Maximum action points, carry weight and the refill each come from one function. The plugin hooks all three at their start, and does nothing if their code isn't as expected.
- The game refills a share of the maximum each second, 6% for humans. A bigger pool would refill faster, and Agility would have nothing left to do. The plugin turns that into a number of points and keeps what combat, chems and perks change.
- The game remembers each result until a stat it depends on changes, and even saves some. Endurance only had health on its list, so the plugin adds the new ones. After loading a save it makes the game work them out again.
- When a gun is taken in hand, the game tells the animations how fast to reload: the gun's own speed, which attachments change, times a bonus. The plugin multiplies that number. It only replaces a number that the game or the plugin itself wrote, so another mod that changes it wins.
- A gun counts as an energy gun if it has the game's laser or plasma keyword, or if it lacks the ballistic and explosive keywords and does another type of damage than physical, like the Flamer and the Cryolator. Rocket launchers count as ballistic.
- The game can't take points away through the refill, and divides by it. So the refill never goes below half a point per second, and the plugin drains points itself. Nothing comes back while it does.
- On Survival the compass uses other settings, which hide enemies. The plugin leaves those alone.

`DerivedStats.log` in the F4SE log folder lists the player's stats and results after each load and each change in MCM, and has a line for each new reload speed and each change in what the armor needs.

`tools/game-checks/extra/reload_and_armor.py` tests reload speed and armor in the real game.

Needs Address Library for F4SE Plugins.
