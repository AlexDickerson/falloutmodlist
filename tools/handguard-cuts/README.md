# Handguard cuts

Makes the MWII M4's handguards parts of their own: each barrel model is split into a bare barrel and a handguard,
built from the player's own files. No model data is kept here, only which triangles go where (`recipe.json`).

## What it does

- The M4 gets a `Handguard` slot and always comes with the standard handguard (new guns and spawns).
- Its 10 barrels keep their ids and stats and use the bare-barrel meshes. Rail slots move to the handguards.
- Each barrel's handguard is a part, with its own loose item and the barrel's bench recipe.
- The plugin's only masters are those its records refer to (the gun mod and what it needs), so removing other gun mods
  doesn't break it. Of the shared parts that put other guns' handguards on the M4, the Mk 18 mod's two move to the handguard
  slot and no longer change stats. The others' source mods are being removed from the list.

## Build

Needs Python with numpy, and the profile with the gun mod and Shared Parts installed (`FO4_MO2`, `FO4_PROFILE`,
`FO4_DATA` override the defaults in `common.py`).

```
python -B build.py       --out "<mod folder>"   # meshes; checks each split against its original
python -B make_plugin.py --out "<mod folder>"   # IronManHandguards.esp
python -B fit.py         --out "<mod folder>"   # the gun bench's misfit file, from fit.json
python -B check.py       --out "<mod folder>"   # reads the plugin back
```

`make_recipe.py` rewrites `recipe.json` after the gun mod or Shared Parts changes; look at the cuts again before using it.

## Load order

`IronManHandguards.esp` loads last: it overrides records that the name plugins also copy. Rebuild it after any change to
the M4's gun or barrel records (balance, names).

## Limits

- Pairs that don't fit (`fit.json`) are not blocked by the game. The gun bench hides them.
- An M4 already in a save has no handguard until one is picked at a workbench.
- The barrels that don't take the standard handguard are shroud, short, T-H4 and Torque. Nothing spawns with them today.
- The built meshes are derived from other authors' models. Don't commit or ship them; each PC builds its own.
- `nifio.py` is a copy of the one in `tools/shared-attachments`.
