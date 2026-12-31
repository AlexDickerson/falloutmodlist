# Animation comparison room

Dev only. Use a new throwaway game. Keep the output folder private and out of the list.
From this directory with the prepared masters, extracted sets and Windows Creation Kit SDK:

```
python room.py "<official>" "<extracted>" "<new private output>"
python scripts.py "<SDK root>" "<new private output>/Scripts"
```

Open with `coc IronManAnimRoom`. Face north. From left to right use Idle,
Walk, Aim, Fire, Next set, Reset and Live swap. Stand clear of the lanes.
Next set rotates the actors by respawning them with their own set keywords.
Reset restores the default order, reference first. Live swap is a diagnostic
that changes keywords and calls the void AttemptAnimationSetSwitch method.
It does not establish that the graph reloaded. Reload the test game if needed.

The ESP adds a keyword-gated subgraph record targeting HumanRaceSubGraphData.
The pack paths come first, preserving the base fallback paths and actor conditions.
No player, synth or first-person entries are targeted. No AnimTextData is supplied.
Use the private manifest beside the output to compare input hashes. Never distribute
the meshes, scripts from the SDK, captures or logs.
