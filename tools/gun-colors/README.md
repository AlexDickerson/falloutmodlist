# Gun colors (prototype)

Player-chosen colors for the MWII M4's standard M-LOK handguard, Ruger Fade Pro stock and standard grip, without
copying any texture. See `build.py`.

    python -B build.py --material <Barrel.BGSM> --stock-material <StockL.BGSM> --grip-material <Pgrip.BGSM>
                       --records <IronManAttachmentNames.esp> --out "Iron Man - Gun Colors"

The materials are the gun mod's own. The plugin loads after `IronManHandguards.esp`. The generated materials are edits
of the gun mod's, so they are built on the player's PC or ours and not committed.

`bgsm.py` reads and writes version 2 material files (layout from ousnius/Material-Editor).

Seen in game: the lookup takes the diffuse's green as stored (handguard, 2026-12-28).
