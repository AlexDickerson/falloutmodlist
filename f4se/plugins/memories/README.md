# Memories

Plays a prepared save as a memory: the player is Nate or Nora for a while, with that save's gear, place and quests, and then goes back to their own game as if nothing had happened, apart from a reward.

This is the round trip only. There is no memory in it yet, and nothing in the game starts one.

## What happens

1. `IronManMemories.Enter("name")` checks that every plugin of the prepared save is loaded, and refuses if one isn't.
2. The game saves as `MemoryReturn` and a number. This save has the number inside, a ticket.
3. The prepared save is copied into the saves folder as `MemoryScene` and loaded. Saving is switched off inside.
4. `IronManMemories.Finish()` writes the outcome into a note outside the saves and loads the save from step 2. `Leave()` does the same without the outcome.
5. The plugin finds the ticket, reads its note and gives the reward if the scene was finished. A second time gives none.

The note begins as "left". So a crash, a death or loading the save from step 2 by hand brings the player back without a reward, and never costs them their game. The save from step 2 is removed on the way into the next memory, once the player has saved after coming back.

Loading undoes only what is in a save. Scenes must not change game settings with `setgs`, MCM settings or files, and must end before a stage that unlocks an achievement.

## Add a memory

Put these into `Data/F4SE/Plugins/IronManMemories`:

- `castle.fos` and `castle.f4se`: a save made with this mod list, with a name of letters, digits, `-` and `_`. Make a new one for every release.
- `castle.ini`, if it has a reward:

```ini
[Reward]
sItem=Fallout4.esm|00000F
iCount=100
```

Put the gun away before you remove items for such a save, or an empty gun stays in hand and is saved too.

For tests, the folder `Documents/My Games/Fallout4/F4SE/IronManMemories/prepared` comes first, or `F4SE/AITests/copy-n/IronManMemories/prepared` in a copy of the game started by [tools/game-slots](../../../tools/game-slots).

`script.py` writes the `.pex` after a change to the functions in the `.psc`. The test in the real game is `tools/game-checks/extra/memory_trip.py`.

## Tested in the game

On 2026-12-27 in a copy with this plugin added: in and back in 6 to 7 seconds each, the reward once, no saving inside, no reward after leaving or loading another save, and a save with a missing plugin refused. Not tested: a real death, a crash inside, a memory with quests.

## Files

- `src/Journey.h`: the order of the steps and every way they can go wrong. Tested without the game.
- `src/SaveFile.h`: reads the plugin list of a save. The layout comes from public descriptions of the format.
- `src/Notes.h`: the notes.
- `src/main.cpp`: the game's side. It saves and loads with the console's commands.
