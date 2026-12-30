# Memories

Plays a prepared save as a memory: the player is Nate or Nora for a while, with that save's gear, place and quests, and then goes back to their own game as if nothing had happened, apart from a reward.

For now a memory is started from the mod settings menu (MCM, "Memories"), a script or the console. Nothing in the world starts one yet. The menu lists `castle-nora` and `castle-nate`; a new memory needs its own button in `data/IronManMemories/MCM/Config/IronManMemories/config.json`.

## What happens

1. `IronManMemories.Enter("name")` checks that every plugin of the prepared save is loaded, and refuses if one isn't.
2. The game saves as `MemoryReturn` followed by a ticket of 16 uppercase hexadecimal digits. The plugin waits for the ticket write and F4SE's post-save message for that save. Both files must stop growing, the .fos must have a readable plugin list followed by data, and the .f4se must be nonempty.
3. The plugin copies the prepared save into the saves folder as `MemoryScene`. A failed copy cancels the trip. If there is no prepared .f4se, the plugin removes any old scene companion. Saving is switched off inside. If the game refuses the request to block saving, the plugin requests a return immediately.
4. `IronManMemories.Finish()` writes the outcome into a note outside the saves and loads the save from step 2. `Leave()` does the same without the outcome.
5. The plugin finds the ticket, reads its note and gives the reward if the scene was finished. A second time gives none.

The note begins as "left". Loading the return before the scene is finished gives no reward. Once the player has saved after coming back, the next trip can remove that return. Starting a load or a new game cancels queued actions from the previous game.

If the return fails twice or a started load takes 180 seconds, the plugin asks the player to load the named `MemoryReturn` save by hand. It keeps saving blocked until a different save loads successfully or a new game starts. The file checks cannot guarantee that a save will load.

Loading undoes only what is in a save. Scenes must not change game settings with `setgs`, MCM settings or files, and must end before a stage that unlocks an achievement.

## Add a memory

Put these into `Data/F4SE/Plugins/IronManMemories`:

- `castle.fos` and its `castle.f4se` if present: a save made with this mod list, with a name of letters, digits, `-` and `_`. Make a new one for every release.
- `castle.ini`, where every part can be left out. A save for Nate and one for Nora each need a copy, such as `castle-nate.ini`:

```ini
[Reward]
sItem=Fallout4.esm|00000F
iCount=100

[Scene]
; The memory is finished 8 seconds after this quest stage: plugin, quest, stage.
sDone=Fallout4.esm|03A457|400
fDoneDelay=8
; 20 seconds after the first stage, set the second if the quest hasn't got there by itself.
; An empty first stage counts from the arrival. More of them: sHelp2, sHelp3 and so on, without a gap.
sHelp1=Fallout4.esm|0AE9A7|400, Fallout4.esm|03A457|301, 20

[Edge]
; Outdoors, a player who stays outside this circle for 10 seconds has left the memory.
fX=0
fY=0
fRadius=12000
fSeconds=10
```

Without `sDone`, a script has to call `Finish()`. Dying counts as leaving, except after the last stage.

Put the gun away before you remove items for such a save, or an empty gun stays in hand and is saved too.

For tests, the folder `Documents/My Games/Fallout4/F4SE/IronManMemories/prepared` comes first, or `F4SE/AITests/copy-n/IronManMemories/prepared` in a copy of the game started by [tools/game-slots](../../../tools/game-slots).

`script.py` writes the `.pex` after a change to the functions in the `.psc`. The test in the real game is `tools/game-checks/extra/memory_trip.py`.

## Game tests

2026-12-30, version 0.2.2: `memory_trip.py` passed again after the recovery changes, and the scene save loaded directly every time. The buttons in the mod settings menu work with real key presses. The Castle fight as Nora ran from start to end; dying and walking away gave no reward. Not tested: a crash inside, a return that fails, and the Queen's fight with a person playing.

On 2026-12-27 in a copy with this plugin added: in and back in 6 to 7 seconds each, the reward once, no saving inside, no reward after leaving or loading another save, and a save with a missing plugin refused. Not tested: a crash inside.

The Castle fight (`castle.ini`, save made by `tools/game-checks/extra/memory_castle.py`), same day: the attack runs from the walk up to the Queen's death, and the plugin brings the player home with the reward. Dying or walking away gives none. The check killed the mirelurks in the courtyard and finally the Queen by command, so how hard the fight is stays open. Making the save can fail: the Minutemen's walk to their places stalled once in three tries. Then run it again.

## Files

- `src/Journey.h`: the order of the steps and every way they can go wrong. Tested without the game.
- `src/Scene.h`: when a memory is over, help for a stuck quest, and the edge. Tested without the game.
- `src/SaveFile.h`: reads the plugin list of a save. The layout comes from public descriptions of the format.
- `src/Notes.h`: the notes.
- `src/main.cpp`: the game's side. It saves and loads with the console's commands.
