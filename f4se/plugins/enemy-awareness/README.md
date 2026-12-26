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
- **Longer, closer search.** The game gives up soon after losing you, and counts a place as searched once an enemy sees it from 7.3 m, so a room gets a glance from its doorway. They now search for 90 seconds, go back to where they lost you every 15 seconds, and walk up to places indoors. A short glimpse of you is enough for that; a noise alone still gets the game's short search, unless somebody has seen you in the last 90 seconds.

Two kinds of teamwork, each with its own switch, so far indoors only:

- **Covering every way into your room.** When you go into a room and stay there, the enemies who fight you together watch its doorways, two at each, and the rest stay back. After 5 to 11 seconds, or longer if you hit one of them, they line up beside the doorways and go in through all of them at once. If they lost you before you got there, they pick the nearest room on the way you were going. They can be wrong. It takes at least two enemies, outside the room, and a room of up to 160 square meters with one to four doorways. A slider sets in how many fights they do this.
- **Pinning you down and going around.** When you shoot at them from the open and slip out of sight, the one with the best view of that place stays on it. Two others go around to it by a way you can't see from there and that keeps out of the first one's line of fire, wait for each other, and come in together. They only know where you shot from, not where you went. It takes at least three enemies, and somebody has to have seen you around the time of the shot. Any other loud noise counts as a shot. A slider sets how often they do this.
- **Giving up a room you rush into.** When you storm a small room with one or two of them in it and there are at least three in the fight, they leave by a doorway they can reach before you, and all of them then cover the doorways as above. Whoever has no such doorway stays and fights. It has `bFallBack` and `fFallBackPercent` in MCM.
- **The last two go back to friends.** Indoors, once only two are left of at least four, and there are friends 15 to 42 m away who aren't in the fight, they stop fighting for the place. One runs while the other shoots, and then they swap. The one who shoots does so at full strength, even outside your view. The friends stay where they are and shoot from there. They all hold for a minute. It has `bRetreat` and `fRetreatPercent` in MCM.
- **Checking the rooms in pairs.** Indoors, once nobody has seen or heard you for 8 seconds, pairs check the small rooms around the last place they knew, nearest first. Two pairs take the first one, each through its own doorway. They look from the middle of a room and into the corners that can't be seen from there. They don't know where you are, so they can miss you. A sight or a sound of you ends it. They have `bSearchInPairs` and `fSearchInPairsPercent` in MCM.
- **Bodies raise the alarm.** In the unmodified game, an enemy who notices a dead friend from up to 5.7 m walks over, looks, and goes back. Now they notice one from 12 m and call the others. To them it is like a noise at the body: everyone near learns that something is wrong there, and nobody learns where you are. Indoors they then check the rooms around it in pairs. Bodies that were there before you came don't count, and neither do strangers, animals, or a friend killed by somebody else they fight. A friend within 11 m, or 28 m without a wall in between, also hears someone fall if there is no fight yet, and comes to look at the spot where it happened. One who comes within 5 m of the body that way raises the alarm too, and friends within shouting distance join in. It has `bBodyAlarm` in MCM.

Your flashlight gives you away. The two switches work with separate awareness on or off:

- **Easy to see.** With the light on, you count as brightly lit, half of your Sneak skill counts, and moving gives you away sooner. The game only does this for a Pip-Boy light, because a flashlight doesn't shine on you.
- **Noticed from behind.** Every 3 seconds, if the light falls on an enemy within 20 m, that is a noise at your place. Not in a fight, where the plans would take it for a shot.

This replaces the mods [Flashlight Stealth Fix](https://www.nexusmods.com/fallout4/mods/76586) and Baka Framework, without a perk or a script. The code is our own.

All numbers are first drafts. The Enemy Awareness page in MCM changes them, and its first switch brings back the game's own awareness. Changes apply when the pause menu closes. MCM keeps them in `Data\MCM\Settings\EnemyAwareness.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\EnemyAwareness\settings.ini`.

## Limits

- Only for enemies that fight the player. Against companions and each other they use the game's behavior.
- Outside of that plan, the search after a group loses you is shared by the group, so enemies come in through whichever is nearest to them. Also shared are the choice to fire suppressively and part of the choice of cover. They read the group's record, which follows you only as long as the settings above allow.
- Enemies look for you every second or two, so tracking times below 2 seconds make them lose you in plain sight.
- An enemy fighting someone else can still use the group's record of you, when it aims at you or weighs you as a second threat while it picks cover.
- Rooms come from the navmesh, which has no heights of furniture: low cover counts as a wall when they pick a place out of your sight. A gap more than about 1.7 m wide, measured on the navmesh, joins two rooms into one.
- The game switches an enemy's combat area off when it finds no path to it, and never on again. The plugin switches it on again while the enemy has an order and sends the enemy to another spot nearby. The log says so.
- In two test sessions of 0.7.3 the game froze about a second after it was told to quit in the middle of a fight. The cause is unknown, and it hasn't happened in the sessions of 0.8.4.
- Code that uses your real position without asking either record isn't covered. The log is there to find it.

## How it works

`src/main.cpp` describes the group's record and the enemy's own state, read from a disassembly of 1.10.163. `src/Awareness.h` decides who knows what, and is tested without the game. `src/Floor.h` finds rooms and doorways, `src/Flank.h` and `src/Sweep.h` hold the plans for a player who is outside or gone, `src/Squad.h` holds the doorway plan and also runs in the simulator (`tools/ai-sim`), `src/Orders.cpp` describes how an enemy is sent somewhere, and `src/Squads.cpp` connects the three. The plugin replaces calls in the game's code, checks all of them first, and changes nothing if one isn't as expected. There are no scripts and no ESP. The figure uses the game's mannequin and hologram effect, and is never written into a save.

`EnemyAwareness.log` in the F4SE log folder lists when an enemy detects or loses you, each shout, the voice line the game accepted for it, how many learned from it and who nearby joined the fight or didn't, and every 5 seconds what each enemy believes and how far that is from where you are. It also lists the room a squad covers, each order, and when the enemy set off and got there.

Needs Address Library for F4SE Plugins.
