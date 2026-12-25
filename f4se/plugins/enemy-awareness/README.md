# Enemy Awareness

Each enemy knows only what it saw, heard or was told about where you are. In the base game a whole group shares one record of you, at once, and gets your real position through walls for 10 seconds.

- **Losing you.** An enemy follows your real position for 2 seconds after it last detected you, and only while you stay within 3.5 m of that place. After that it acts on the last place it knew.
- **Shouts.** An enemy that detects you shouts 1.5 seconds later, and every 5 seconds while it still does. Members of its group within 30 m learn where you were as far as the shouter knows, not where you are now. Kill it before it shouts and nobody learns anything. Enemies within 30 m that aren't in the fight yet join it, through walls too, if the game's own rules say they would help the shouter. They also learn that place.
- **Noise.** A noise or a shot gives the enemy that hears it a place near it, not your position.
- **No idea.** An enemy that is in the fight but knows nothing heads for the nearest member of its group that does.
- **Last seen.** Once no enemy follows you any more, a figure of light stands where they last saw you.

Three changes to how enemies move have their own switches, and work with separate awareness on or off:

- **Off-screen enemies hold back less.** While two or more enemies fight you, the game takes away the offense of those you aren't looking at, all of it for most raiders and Gunners. They wait longer in cover, attack for less time and throw no grenades. They now keep at least half.
- **Closer cover indoors.** The game rejects new cover within 7.3 m of you, which rules out most of a room. Indoors this is now 3.5 m.
- **Longer, closer search.** The game gives up soon after losing you, and counts a place as searched once an enemy sees it from 7.3 m, so a room gets a glance from its doorway. They now search for 90 seconds, go back to where they lost you every 15 seconds, and walk up to places indoors.

All numbers are first drafts. The Enemy Awareness page in MCM changes them, and its first switch brings back the game's own awareness. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\EnemyAwareness.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\EnemyAwareness\settings.ini`.

## Limits

- Only for enemies that fight the player. Against companions and each other they use the game's behavior.
- The search after a group loses you is still shared by the group: nobody is assigned a doorway, so enemies come in through whichever is nearest to them. Also shared are the choice to fire suppressively and part of the choice of cover. They read the group's record, which follows you only as long as the settings above allow.
- Enemies look for you every second or two, so tracking times below 2 seconds make them lose you in plain sight.
- An enemy fighting someone else can still use the group's record of you, when it aims at you or weighs you as a second threat while it picks cover.
- Code that uses your real position without asking either record isn't covered. The log is there to find it.

## How it works

`src/main.cpp` describes the group's record and the enemy's own state, read from a disassembly of 1.10.163. `src/Awareness.h` decides who knows what, and is tested without the game. The plugin replaces calls in the game's code, checks all of them first, and changes nothing if one isn't as expected. There are no scripts and no ESP. The figure uses the game's mannequin and hologram effect, and is never written into a save.

`EnemyAwareness.log` in the F4SE log folder lists when an enemy detects or loses you, each shout, the voice line the game accepted for it, how many learned from it and who nearby joined the fight or didn't, and every 5 seconds what each enemy believes and how far that is from where you are.

Needs Address Library for F4SE Plugins.
