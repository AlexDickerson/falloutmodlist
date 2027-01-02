# Modlist snapshot

A copy of the parts of the MO2 setup that we make ourselves, plus an inventory of the rest. The live folder stays the working copy. Keep this checkout outside it, or Wabbajack will try to match these files.

## What is here

| Path | Contents |
|---|---|
| `live/profiles/` | Mod order, plugin order, plugin groups and the profile's game INIs |
| `live/mods/` | Our own plugins, script sources and MCM settings, in the same folders as in MO2 |
| `live/tools/` | Our xEdit scripts and the JSON files they read |
| `live/wabbajack.compiler_settings` | Wabbajack compiler settings, without the local image path |
| `mods.csv` | Every installed mod with its Nexus mod and file IDs, version and archive name |
| `plugins.csv` | Size and SHA-256 of every plugin, so an edit to another author's plugin shows up as a changed line |

Some of these mods are switched off. The `enabled` column in `mods.csv` says which. Nothing in `WeaponBalance.esp` refers to `LL_Inject_Manager.psc`.

## Updating it

1. Close MO2.
2. Run `python modlist/snapshot.py`. Give the MO2 folder as an argument if it has moved. It only reads from that folder.
3. Check `git diff --stat`, then commit.

Mods named `Iron Man - ...` are copied whole, so name our new mods that way and keep other authors' files out of them. Anything else of ours has to be added to `FILES` in `snapshot.py`.

Plugins are binary, so git shows that one changed but not how. Use "Compare to..." in xEdit to see the records.

## What is left out

- The gun mods, which are no longer in Mod Organizer: [guns/gun-mods.tsv](../guns/gun-mods.tsv) lists them with their Nexus numbers.
- The hair, face, lighting and replacer mods that are merged into `IronManVisuals.esp`: [visuals/visual-mods.tsv](../visuals/visual-mods.tsv).
- Mod archives and other authors' files, including the merged `Assets - ...` archives. `mods.csv` says where to get them again, except for the 12 merged asset mods, F4SE, Halffaces Models and the few other rows with no Nexus ID.
- Saves, logs, xEdit backups, the MO2 program and the tools.
- `ModOrganizer.ini`: window positions, local paths and recent folders that change every session.
- Settings edited inside other authors' mods, such as `Buffout4.toml`. These edits are not recorded anywhere in this repository.

The record of edits to 379 plugins by other authors is kept in the private archive repository. This repository is public, so don't add it here.
