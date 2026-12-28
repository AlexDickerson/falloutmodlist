# Gun colors (prototype)

Player-chosen colors for the MWII M4's handguards, stocks, grips and magazines, without copying any texture.
One color slot for each kind of part: factory, black, olive, grey, tan. See `build.py`.

    python -B build.py --mo2 "<Mod Organizer folder>" --profile "AI Tests" --out "Iron Man - Gun Colors"

The plugin loads after `IronManHandguards.esp`, and in Mod Organizer the mod goes below it in the left pane (wins over
it): eight of the handguard meshes are replaced by copies whose only change is the material's path. Rebuild after
`handguard-cuts`. The generated materials are edits of the gun mods' own, so they are
built on the player's PC or ours and not committed. `parts.json` lists the options, how each material is painted and
what is left out and why; it was made by sampling each model's diffuse under its own triangles. Redo that when the
gun mod or the shared parts change.

`bgsm.py` reads and writes version 1 and 2 material files (layout from ousnius/Material-Editor).

Seen in game (2026-12-28): the M-LOK handguard, the Ruger Fade Pro stock and the standard grip, built by the version
before `parts.json`. The other options, the magazines and version 1 materials have only been rendered offline.
