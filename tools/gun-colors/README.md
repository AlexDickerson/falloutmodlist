# Gun colors (prototype)

Player-chosen colors for the MWII M4's standard M-LOK handguard, without copying any texture. See `build.py`.

    python -B build.py --material <Barrel.BGSM from the gun mod> --out "Iron Man - Gun Colors"

The plugin loads after `IronManHandguards.esp`. The generated materials are edits of the gun mod's own, so they are
built on the player's PC or ours and not committed.

`bgsm.py` reads and writes version 2 material files (layout from ousnius/Material-Editor).

Not yet seen in game: whether the lookup takes the diffuse's green as stored. If the colors come out unchanged or
grey all over, the table needs to be indexed by linear values instead.
