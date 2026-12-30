# Ammo Switch

Lets a gun load more than one ammo type. Ammo stays plain ammo: nothing is attached to the gun and its record is not changed.

- **B** chooses the ammo that the next reload loads, by the rules of [Magazines](../magazines). Without Magazines 0.7.0 or newer, B goes through the types you carry and reloads at once.
- Loaded rounds are not lost. The game takes a round from the inventory only when it is fired.
- The choice is remembered per type of gun, not per copy, and is stored in the F4SE save file. Equipping that gun again loads the same ammo. If you have run out of it, the gun uses its standard ammo.
- The key does nothing while the gun is holstered, firing or reloading, or while the game is paused. If the game refuses to reload at that moment, such as during a bash, the gun keeps its ammo and rounds.
- It only applies to the player. NPCs keep using each gun's standard ammo.

Change the key in `F4SE/Plugins/AmmoSwitch.ini`. It is read when the game starts.

## Add ammo types

Open `AmmoSwitch.esp` in xEdit. Don't rename the file or renumber `IronMan_AmmoGroups`, because the DLL looks them up.

1. Create the new ammo record.
2. Add it to the form list for its caliber, after the standard ammo. For a new caliber, create a form list and add that list to `IronMan_AmmoGroups` (`800`).

A gun belongs to the list that contains the ammo it is chambered for, so changing the caliber at a workbench changes the list too. Put each ammo in one list only. Fusion cores and other ammo with a charge are skipped.

The ESP now has one group, 5.56, with the standard round and a test round, `IronMan_Ammo556AP`. Its damage of 50, against 65 for the standard round, is a placeholder. It has no armor effect yet and nothing in the world drops it.

## Shells

`F4SE/Plugins/AmmoSwitch_Shells.txt` groups the 12 gauge, 20 gauge and .410 buckshot shells with their slugs, without the ESP. The game takes the number of pellets from the gun, so the file also has the number for each shell. While a gun holds a listed shell that isn't its own, it gets that shell's pellets and projectile, and its own again afterwards. Only the data of that one gun in the player's hands changes. Damage comes from the shell.

`include/AmmoSwitchAPI.h` gives other plugins the types and starts a change.

## How it works

The game keeps the ammo a gun has loaded apart from the gun, in `EquippedWeaponData`. The shot, the reload and the ammo counter use that value, so the DLL changes it, empties the magazine and starts the game's normal reload.

The gun's own data still names its standard ammo, and four places in the game rely on that. Each has one hook, for the player only:

| Where | Without the hook |
| --- | --- |
| `AIProcess::SetEquippedItem` | Equipping the gun loads the standard ammo again. The hook puts the remembered ammo back. |
| The condition for firing | "Missing required ammo", because the loaded ammo is not the gun's own. |
| The condition for reloading | It counts the standard ammo, so the gun can't reload if you carry none of that. |
| `AddInventoryItem` | Picking up standard ammo loads it in place of the chosen type. |

The item card in the Pip-Boy still names the standard ammo.

Needs Address Library for F4SE Plugins. The log is `AmmoSwitch.log` in the F4SE log folder. Its first lines say how many groups were loaded, and each switch adds a line.
