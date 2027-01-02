# Damage Threshold

Changes how armor works: armor subtracts from the damage of a hit, and only armor on the body part that was hit counts. This covers gunshots, melee, creature attacks and explosions. The design is in Linear issue ALE-157.

**The rule is off by default.** The plugin then only records hits, including what the rule would have done.

## Rule

`damage = hit - threshold`, but at least 5% of the hit.

The threshold is the rating of every piece covering the body part, plus the target's own resistance (creatures, robots, perks). It is the same for the player and everyone else.

- Each pellet of a shotgun meets the whole threshold with its part of the damage. 8 pellets with 200 damage in all do 120 against 10 armor and 40 against 20. The same goes for every gun that fires several projectiles at once, such as a laser with a splitter.
- An outfit in the body slot covers torso, arms and legs. Pieces in unnamed slots count as torso.
- A suit from `IronManSuits.esp` has its own rating for each part of the body, which its attachments set through keywords. Energy and the other kinds still use one rating for the whole suit. See [suit-parts](../../suit-parts).
- The game's own armor penetration is ignored. Ammunition that pierces armor comes from another plugin, see below.
- Physical and energy damage each meet their own resistance, so a weapon that does both is reduced twice. Physical damage in a weapon's list of damage types is added to its main damage first, and they meet armor once, together.
- Bonuses count before armor, each for the damage it belongs to: a perk for energy damage doesn't raise the poison in the same hit.
- Fire, cold and electric damage meet the energy rating, or a rating of their own on armor that has one. The rating belongs in the armor's damage resistances, with the damage type `dtFire`, `dtCryo` or `dtElectrical`.
- Burning and other lasting effects meet the threshold once, with the damage of the whole effect. 5 a second for 8 seconds is 40, so a threshold of 20 halves every second of it. They meet the armor of the least covered body part, head included, so one bare part means full damage, less the target's own resistance. The game decides which resistance an effect meets: the base game's burning effects name energy. `IronManDamageTypes.esp` corrects that to fire.
- An explosion meets the average armor of the six body parts (torso, head, arms and legs), bare ones included. This also covers explosions that do their damage through an instant effect, such as pulse and plasma grenades.
- A spray, such as a flamer's or the Cryolator's, hits many times a second for little. A second of it meets the threshold once, so each hit meets a small part of it.
- Changing clothes in the moment of a hit can make the armor unreadable. The plugin tries three times. After that, this one hit meets only the target's own resistance, without what armor, perks and effects add.
- Poison bypasses the rule and keeps the game's formula. So does radiation.
- The game ignores armor for collisions and some scripted damage, and so does the rule. They are logged.

## Settings

`Data\F4SE\Plugins\DamageThreshold.ini` is optional. It is read when the game starts.

```ini
bApplyRule = 0        ; 1 turns the rule on
bLogHits = 1          ; 0 stops the hit log
fMinimumDamage = 0.05 ; share of a hit that always gets through
```

## For other plugins

A plugin can change a hit's damage and the threshold it meets, for example for armor-piercing ammunition, or be told how each hit turned out. Include [DamageThresholdAPI.h](include/DamageThresholdAPI.h), which explains how.

## Hit log

`Documents\My Games\Fallout4\F4SE\DamageThreshold-hits.tsv`, started again each time the game starts. The last five are kept, `DamageThreshold-hits.1.tsv` being the newest of them. It holds four kinds of tab-separated lines, and its first lines name the columns:

- `armor`: a hit at the armor step, with its damage before and after.
- `step`: one kind of damage in that hit, with the game's share and the rule's.
- `effect`: burning and the like, when the game works out how much of it the target resists.
- `dealt`: the same kind of hit when the target takes it. If its damage doesn't fit the `armor` line, something changed it in between. Limb multipliers and pellet splitting also happen in between.

Turn `bLogHits` off for normal play.

## Compatibility

**Turn off Energy Weapon Calculation Fix.** It works out the damage of guns and melee again after the rule, with the game's formula, so the rule has no effect on them. The bug it fixes, bonuses that count only after armor for energy damage, is fixed here too while the rule is on.

For 1.10.163 with Address Library. The addresses were read from a disassembly of that version. If a function doesn't start with the expected bytes, the plugin changes nothing and says so in `DamageThreshold.log`.
