# Critical Hits

Any hit outside VATS can be critical, by a percentage chance, as in the older Fallout games. With the default `bLuckForNPCs = 0`, only the player's attacks use these rules. NPC attacks keep the game's own chance and critical damage and receive none of the effects below.

`chance = (Luck + perks and items) * chance per Luck of the weapon type + extra chance of the weapon`

A critical hit adds no damage and ignores no armor. It has an effect that depends on the type of weapon instead, set in the ini.

| Effect | What it does | Draft setting |
| --- | --- | --- |
| `ap` | The shooter gets action points back | Bolt actions |
| `stagger` | The target staggers, at most once every 4 seconds. Not in power armor, and not the races and keywords in `[StaggerImmune]` | Shotguns |
| `limb` | Extra damage to the limb that was hit | Pistols |
| `suppress` | The target and enemies within 5 meters are suppressed for 3 seconds. In cover, they stay down and don't attack | LMGs |

Every later shot of such a gun that passes within 2 meters of a suppressed enemy renews it, because nobody can be hit once everyone is down. Walls don't count. Suppression does nothing to enemies in the open or to those that don't use cover, such as creatures and melee fighters.

A critical hit shows the hit marker larger and in red, with the sound the game plays for it. This replaces the text "Critical Strike on". Color and size are in the ini, and `bHitMarker = 0` brings the text back. It uses the marker of whichever HUD mod is installed. VATS criticals show it too.

## What changes the chance

| Source | Where |
| --- | --- |
| Luck and the type of weapon | `[ChancePerLuck]` in the ini. Gun types come from `IronMan_GunFamilies.txt`, see [tools/gun-families](../../../../tools/gun-families) |
| One weapon, or any weapon with a keyword | `[ExtraChance]` in the ini. For an attachment, let it add a keyword to the gun and list that keyword |
| Perks | A perk entry "Mod My Critical Hit Chance" in xEdit, with any conditions. "Add Value" 5 counts as 5 more Luck. The target's perks can use "Mod Enemy Critical Hit Chance". Overdrive works this way and counts as 25 |
| Items | An effect that raises the actor value `CritChance`. 5 counts as 5 more Luck |

The last two are the game's own: it already rolls for every hit, but the chance is 0 without such a perk or item. This plugin adds the first two to that roll, and lets the type of weapon scale what perks and items add. The base game's Luck perks don't change the chance.

Nothing raises the effects: not Better Criticals, magazines or bobbleheads, and not a weapon's own critical multiplier, which gun mods set to anything from 0 to 15. The balance pass has to give those perks another effect.

## Details

- All pellets of a shotgun blast share one roll, and extra limb damage is split over them. `ap` would count for each pellet, so don't give it to shotguns.
- Legendary effects and perks that need a critical hit work on these as well.
- Explosions, grenades and launchers get no chance from Luck, and bashing keeps the chance the Basher perk gives.
- VATS and its critical meter stay as they are.

## Settings

`Data\F4SE\Plugins\CriticalHits.ini`, read when the game starts. The numbers are a first draft.

`CriticalHits.log` in `Documents\My Games\Fallout4\F4SE` lists every critical hit while `bLogCriticals` is 1. Turn it off for normal play.

## Compatibility

For 1.10.163 with Address Library. If the game's code isn't as expected, the plugin changes nothing and says so in the log. If only the code for cover is different, only suppression is off.

It replaces [Critical Hits Outside of VATS](https://www.nexusmods.com/fallout4/mods/12653), which does part of this with a perk. Don't use both.
