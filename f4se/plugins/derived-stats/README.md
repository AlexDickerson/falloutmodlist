# Derived Stats

Ties more of the player's stats to SPECIAL. The base game gives action points to Agility alone and carry weight to Strength alone.

| Stat | Gives | 1 | 5 | 10 |
| --- | --- | --- | --- | --- |
| Endurance | Maximum action points: 50 + 10 per point | 60 | 100 | 150 |
| Agility | Action points back per second: 1 + 1 per point (75% of that in combat) | 2 | 6 | 11 |
| Strength and Endurance | Carry weight: 175 + 10 per point of Strength + 5 per point of Endurance | 190 | 250 | 325 |
| Perception | How far away enemies show on the compass: 10 m per point | 10 m | 50 m | 100 m |

Sprinting costs 10 action points per second. These are first drafts.

Other parts of SPECIAL live in their own plugins: [weapon-strength](../weapon-strength) for handling guns and [critical-hits](../critical-hits) for Luck. Health comes from `IronManPlayerHealth.esp` and doesn't depend on Endurance.

## Settings

The Derived Stats page in MCM. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\DerivedStats.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\DerivedStats\settings.ini`.

The plugin writes these game settings after all ESPs have loaded, so what an ESP says about them has no effect: `fSprintActionPointsDrainMult`, `fSprintActionPointsEndBase`, `fSprintActionPointsEndMult`, `fPerceptionCompassBase` and `fPerceptionCompassMult`. The cost of sprinting therefore applies to everyone. Everything else is for the player only.

## How it works

There are no scripts and no ESP. Checked in a disassembly of 1.10.163:

- Maximum action points, carry weight and the refill each come from one function. The plugin hooks all three at their start, and does nothing if their code isn't as expected.
- The game refills a share of the maximum each second, 6% for humans. A bigger pool would refill faster, and Agility would have nothing left to do. The plugin turns that into a number of points and keeps what combat, chems and perks change.
- The game remembers each result until a stat it depends on changes, and even saves some. Endurance only had health on its list, so the plugin adds the new ones. After loading a save it makes the game work them out again.
- On Survival the compass uses other settings, which hide enemies. The plugin leaves those alone.

`DerivedStats.log` in the F4SE log folder lists the player's stats and results after each load and each change in MCM.

Needs Address Library for F4SE Plugins.
