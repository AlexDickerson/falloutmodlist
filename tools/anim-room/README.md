# Animation comparison room

Dev only. Use a new throwaway game. Keep the output folder private and out of the list.
From this directory with the prepared masters, extracted sets and Windows Creation Kit SDK:

```
python room.py "<official>" "<extracted>" "<new private output>"
python modded.py "<plugin snapshot>" "<new private output>" "<official>"
python scripts.py "<SDK root>" "<new private output>/Scripts"
```

Open with `coc IronManAnimRoom`. Face north. From left to right use Idle,
Walk, Aim, Fire, Next set, Reset and Live swap. The following buttons change
faction, sex, weapon and action, play the action, toggle repeat, step back
one action or weapon, and give test hotkeys. Stand clear of the lanes.
The Get comparison hotkeys button uses favorite slots 1 and 2 on this throwaway save. It gives
200 uses each of Cycle and Spread for the room or nearby human raiders and
Gunners. A keyword change may leave an already loaded graph unchanged.
Weapons include the eight base categories and five from enemy loadout pools.
The private IronManAnimWeapons.esp must load after IronManAnimRoom.esp
and those five gun plugins. It includes two private range weapons to preserve the
heavy and launcher grips without modifying the power armor rules. Keep it out of version control.
The action buttons issue requests. State, weapon and graph can reject them.
In particular check flinch location, ammunition, grenade, sprint and jump visually.
Next set rotates the actors by respawning them with their own set keywords.
Reset restores the default order, reference first. Live swap is a diagnostic
that changes keywords and calls the void AttemptAnimationSetSwitch method.
It does not establish that the graph reloaded. Reload the test game if needed.

The ESP adds a keyword-gated subgraph record targeting HumanRaceSubGraphData.
Each folder is searched in player (when selected), shared, then original order.
For movement, the pack's MT Player and Neutral folders come before archetype paths.
For custom guns the pack grip comes first. Without an AnimsGrip keyword, the
adapter uses WeaponType. Only assault grips promote the root above custom paths.
No records override HumanRace, the player's graph or any weapon base.
No player, synth or first-person entries are targeted. No AnimTextData is supplied.
Use the private manifest beside the output to compare input hashes. Never distribute
the meshes, scripts from the SDK, captures or logs.

## Direct player

The scripts.py command also builds two light IDLE plugins and a private lookup script.
The two banks keep 3,133 IDLE records inside the light-plugin ID limits.
Keep both IronManClips plugins with the room. The other private plugin
isolates the five weapon masters from the comparison room. All generated ESPs stay in private output.

The last six buttons play the current group directly, move forward or back
one group, skip forward or back 25 groups, and toggle direct repeat.
Only sets with a matching clip play. The reference stays untouched. The
accepted count is the number of true PlayIdle results, not proof of visible
motion. Each group combines matching folder and file names. Player variants
prefer their Player file, falling back to the shared one. Additive names
ending in add are indexed in the private TSV only.

For a particular clip use the zero-based group number from the generated
clips.tsv next to the output. Resolve the controller with Console Bridge
using `!id IronManAnimRoom.esp 000805`. With that reference selected, use
`cf Preview 0 7` for the first hit clip on the seventh set alone or
`cf Preview 0 0` for all applicable lanes. `cf ActionNumber 2` requests
aim and `cf WeaponNumber 2` selects pistol. Action and weapon numbers are
zero based in IMAnimDesk.psc. Reset after testing live keywords.

The TSV distinguishes player-only source paths, additive clips and unknown
natural triggers. A folder match cannot prove an NPC will request a file.
Use `python verify.py "<output>" "<input manifest>"` to check the full build.
