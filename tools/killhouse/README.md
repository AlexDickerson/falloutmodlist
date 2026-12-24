# Killhouse

Builds an indoor course for testing enemy AI, mainly the Enemy Awareness plugin. Dev only: keep it out of the Wabbajack list.

## In game

- `coc IronManKillhouse` takes you to the control room. A button next to the gear range's arrival point does the same, and a button here goes back.
- Buttons in the control room: raiders, Gunners, or clear everyone out. A new run is ready after 15 seconds, because the awareness plugin can remember the last one that long. The same buttons reset a run.
- Seven enemies stand in the house and three hold an outpost behind it. They stand still until they notice you. No script starts a fight.
- When the last enemy in the house dies, a message gives the seconds since first contact.
- Enemies take stats, gear and looks from the live enemy records, so balance changes show up without a rebuild.

## What the layout is for

| Part | Test |
| --- | --- |
| Spotter's room, behind the only door | One enemy sees you, the others can't. They should learn it from a shout: they are 11 to 25 m away. |
| Outpost, 37 m from the nearest enemy in the house | Out of earshot of a 30 m shout, and it can't see into the house. |
| House rooms, each with two or more ways in (except the spotter's) | Breaking line of sight, flanking, the last-seen figure. |
| Corridor and yard, 32 m of open view | Longer shots and moving between cover. |

`enemies.csv` in the build lists every enemy's reference ID, group and room, to match against `EnemyAwareness.log`.

## Build

```
python build.py --data "<folder with Fallout4.esm>" --out ready
python check.py --data "<same folder>" --out ready --map plan.svg
```

- `layout.py` is the floor plan: walls, openings, cover, enemies. One unit is 128 game units (1.8 m).
- `navmesh.py` makes the walking paths and cover edges, in the format of the base game's own indoor rooms.
- `check.py` reads the finished plugin again: links, IDs, that the paths are in one piece and clear of walls, that cover edges have something of the right height behind them, and the distances and sight lines above.
- `ids.json` holds the permanent IDs. Keep it: saves and the enemy table depend on them. The arrival marker is `IronManKillhouse.esp:801`.
- The plugin is light, needs only `Fallout4.esm`, and loads directly before `GearTest.esp`.

## Scripts

The compiled `.pex` files are in `scripts`. To compile after a change, you need Bethesda's Papyrus compiler, its base scripts, and `mono` when not on Windows:

```
python compile.py --compiler "<Papyrus Compiler folder>" --base "<Base scripts folder>"
```

The compiler only writes assembly here (`-op`), and `pasm.py` turns that into a `.pex`, because Bethesda's assembler crashes under Wine.
