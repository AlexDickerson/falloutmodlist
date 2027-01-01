# Animation comparison room

The room is optional development content. Use a new throwaway game. Keep the combined build private as an intermediate.
From this directory with the prepared masters, extracted sets and Windows Creation Kit SDK:

```
python room.py "<official>" "<extracted>" "<new private output>"
python modded.py "<plugin snapshot>" "<new private output>" "<official>"
python scripts.py "<SDK root>" "<new private output>/Scripts"
```

## Split the verified build

Use isolated xEdit Data and script folders. Copy the three intermediate plugins
into Data. Make a second copy of IronManAnimRoom.esp named IronManEnemyAnimations.esp
and a second copy of IronManAnimWeapons.esp named IronManEnemyAnimGuns.esp.
After the external masters load the core copy first, then the three original
plugins, then the gun copy. Run SplitAnimations.pas through Run-xEdit.ps1
with ClaudeMasters.pas beside it and split.txt as the report in Edit Scripts.
Use only a successful run in a fresh output directory. The script exports
four plugins to Edit Scripts and discards changes to its inputs.

- The regular mod owns the intermediate Meshes tree, IronManEnemyAnimations.esp
  and IronManEnemyAnimGuns.esp. Load the gun adapter after the core and five
  gun masters. IMEnemyADSH and IMEnemyJunePlayer are available to later actor
  assignments. Each uses its own graph and HumanRace armor. The regular plugins
  contain only new race records.
- The optional mod owns the exported IronManAnimRoom.esp and
  IronManAnimWeapons.esp plus the intermediate IronManClips0.esp and Scripts.
  Load it after the regular mod. Replace the entire prior room folder.

Run `python verify_split.py "<intermediate>" "<regular>" "<optional>"`
after verifying the intermediate. Reload the final plugins in xEdit and
check all records. Keep assets and generated plugins private.

## Using the room

Open with `coc IronManAnimRoom`. Face north. From left to right use Idle,
Walk, Aim, Fire, Next set and Reset. The next buttons change faction, sex,
weapon and action, play the action, toggle repeat and step back one action
or weapon. Stand clear of the firing lanes. Use the console to call
`cf Press 5` on the controller to reset or `cf Press 4` to rotate the
two test subjects by respawning them. Reference stays in place.
After Reset the order is Reference, ADS H, June 2022 player. These are
test actors. The room assigns no tiers to ordinary enemies. Keep the June
shared paths for fallback when a player clip is absent.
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
human graph do not automatically reach race copies. The optional weapons plugin supplies heavy and launcher test weapons.
The regular gun adapter targets the two copied graphs separately. Keep meshes, generated plugins, SDK inputs, captures and logs private.

## Direct player

The two selected sets use one light plugin, IronManClips0.esp. Keep the
room, test weapons, clip bank and four scripts together in a fresh mod
folder. Replace the entire old test mod to retire the old bank and assets.
Use `scripts.py` with `--existing` to check a bank prepared in xEdit while
compiling the private index. Keep all generated ESPs private.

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
`cf Preview 0 2` for group zero on June 2022 player alone or
`cf Preview 0 0` for all applicable lanes. `cf ActionNumber 2` requests
aim and `cf WeaponNumber 2` selects pistol. Action and weapon numbers are
zero based in IMAnimDesk.psc.

The TSV distinguishes player-only source paths, additive clips and unknown
natural triggers. A folder match cannot prove an NPC will request a file.
Use `python verify.py "<output>" "<input manifest>"` to check the full build.
