# Animation comparison room

Dev only. Use a new throwaway game. Keep the output folder private and out of the list.
From this directory with the prepared masters, extracted sets and Windows Creation Kit SDK:

```
python room.py "<official>" "<extracted>" "<new private output>"
python modded.py "<plugin snapshot>" "<new private output>" "<official>"
python scripts.py "<SDK root>" "<new private output>/Scripts"
```

Open with `coc IronManAnimRoom`. Face north. From left to right use Idle,
Walk, Aim, Fire, Next set and Reset. The next buttons change faction, sex,
weapon and action, play the action, toggle repeat and step back one action
or weapon. Stand clear of the firing lanes. Use the console to call
`cf Press 5` on the controller to reset or `cf Press 4` to rotate the
twelve test subjects by respawning them. Reference stays in place.
There are no live swap or hotkey buttons in this build.

Each set gets a private HumanRace copy with HumanRace as its armor race
and its own subgraph. Only test subjects use those copies. The room leaves
Reference on HumanRace. Weapon searches promote the matching pistol,
straight grip or assault folder. Other folders are interleaved with their
originals. The root carries assault poses, so it stays behind pistol and
shotgun folders for those weapons. Movement prefers a matching player
or neutral folder before the original archetype. No set keyword selects
animations. The desk still uses the set array to count lanes.

Use a fresh game. Compare the drawn weapon over several idle cycles.
The action buttons request animations and the game can reject them.
Check each movement, shot and hit visually. Additions to the original
human graph do not automatically reach race copies. The private weapons
plugin supplies heavy and launcher test weapons and requires its five gun
masters. It targets each copied graph separately with the supported third-person
weapon entries. Load it after the room and all five gun plugins. Keep meshes, generated plugins, SDK inputs, captures and logs private.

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
