# Reload option

A light plugin with one quest and one small script. It keeps the **Tactical Reload** option of See-Through Scopes switched on, so rifles reload with rounds left in the magazine. It replaces the patched `GunBehavior.hkx`, which can't be in a released list. Tracked in ALE-186.

## Why it's needed

See-Through Scopes replaces the first-person gun behavior. Its version accepts the mid-magazine reload event only while `fSTSPatchTactialReload > 0.5`, and that is off by default. The holotape option turns it on by calling `setPatchTacticalReload(True)` on the scope mod's quest. This script makes the same call.

It runs when a game starts, on every load, and again 15 seconds after each. It also sets the global `SeeThroughScopesPatchTacticalReload` to 1, because the scope script copies that global over its own setting once, after leaving the Vault.

Overriding the global in a plugin isn't enough: a save past the Vault never reads it again, and `coc` from the main menu never reaches that point.

## Build

```
python build.py "<output>/Iron Man - Reload Option"
```

- `IronManReloadOption.psc` is the readable version of the script. `build.py` holds the same code as instructions, because the Papyrus compiler isn't part of this setup. Change both together.
- The plugin's only master is `Fallout4.esm`. `3dscopes.esp` is looked up by name, so removing the scope mod can't stop the game from starting.
- If See-Through Scopes updates, check that the form IDs in `build.py` and `setPatchTacticalReload` still exist. Last checked with 2.7.1.

## Check in game

`sqv SeeThroughScopesControllerQuest` should list `fPatchTacticalReload` as 1. Then, with the patched file switched off, reload an M4A1 and an AK-74 with rounds left, on a new game and on an older save.

Turning the option off in the holotape lasts until the next load.
