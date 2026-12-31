# Animation comparison room

Dev only. Use a new throwaway game. Keep the output folder private and out of the list.
From this directory with the prepared masters, extracted sets and Windows Creation Kit SDK:

```
python room.py "<official>" "<extracted>" "<new private output>"
python modded.py "<plugin snapshot>" "<new private output>"
python scripts.py "<SDK root>" "<new private output>/Scripts"
```

Open with `coc IronManAnimRoom`. Face north. From left to right use Idle,
Walk, Aim, Fire, Next set, Reset and Live swap. The following buttons change
faction, sex, weapon and action, play the action, toggle repeat, step back
one action or weapon, and give test hotkeys. Stand clear of the lanes.
The last button uses favorite slots 1 and 2 on this throwaway save. It gives
200 uses each of Cycle and Spread for the room or nearby human raiders and
Gunners. A keyword change may leave an already loaded graph unchanged.
Weapons include the eight base categories and five from enemy loadout pools.
The optional private IronManAnimWeapons.esp must load after IronManAnimRoom.esp
and those five gun plugins. Keep it out of version control.
The action buttons issue requests. State, weapon and graph can reject them.
In particular check flinch location, ammunition, grenade, sprint and jump visually.
Next set rotates the actors by respawning them with their own set keywords.
Reset restores the default order, reference first. Live swap is a diagnostic
that changes keywords and calls the void AttemptAnimationSetSwitch method.
It does not establish that the graph reloaded. Reload the test game if needed.

The ESP adds a keyword-gated subgraph record targeting HumanRaceSubGraphData.
The pack paths come first, preserving the base fallback paths and actor conditions.
No player, synth or first-person entries are targeted. No AnimTextData is supplied.
Use the private manifest beside the output to compare input hashes. Never distribute
the meshes, scripts from the SDK, captures or logs.
