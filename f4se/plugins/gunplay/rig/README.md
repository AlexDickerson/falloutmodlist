# Rig

A worn chest rig decides what the player can reach in a fight: how many spare magazines each gun gets, how many Stimpaks and grenades, and which consumables. A screen shows the rig and its pouches. It is the second part of the [magazines and rig design](https://claude.ai/artifact/AN7DWcyqW5mMwHcaDLy8jA).

- `IronManRig.esp` has three rigs and the rig pouch. A rig goes over any armor (body slot 59) and doesn't show on the body.
- **Magazine pouches** belong to a weapon slot of the inventory panel: primary 1, primary 2 or sidearm. A pouch holds one magazine for a primary or two for a sidearm, and magazines over 40 rounds take two pouches. A gun without a pouch still gets one spare magazine. Once the spares are used up, a reload takes 3 times as long ([Magazines](../magazines)).
- **Ammo**: a pouch also has the ammo for its magazines, if [Ammo Switch](../ammo-switch) knows more than one type for the gun. After a change, each magazine takes 3 seconds to refill once the menu is closed, and isn't there in a fight that starts earlier. MCM sets the seconds, and whether it works anywhere or only at settlements. Of two pouches that share a large magazine, one is enough to choose.
- **Stimpaks and consumables**: in a fight only the Stimpaks on the rig and the items chosen for the consumable pouches can be used, two for each pouch. Without a rig that is one Stimpak. Items picked up in a fight go to the backpack. While a menu pauses the game, only one of an item can be used, because the game carries out only one.
- **Grenades and mines**: in a fight as many can be thrown as the rig has grenade pouches, of whatever kind is equipped. Without a rig that is one. The throw key then says that none is left, and a short press still bashes.
- **After a fight**, once 5 seconds pass without combat, everything is refilled from the backpack. Nothing moves in the inventory.
- **Rig pouches** can be added to a rig's free places, as a pouch of any kind, and taken off again.
- In a fight the rig can't be changed, put on or taken off. In power armor the rig worn before still counts.
- Each character gets the simplest rig once they carry a gun, even with weapon slots off or Field Inventory absent. Melee weapons, grenades and mines do not count. No other source yet: `help "chest rig" 4` in the console lists the others.

| Rig | Magazine pouches | Stimpaks | Grenades | Consumable pouches | Pouches that can be added |
| --- | --- | --- | --- | --- | --- |
| Scavenger's chest rig | 4 | 2 | 2 | 1 | 1 |
| Patrol chest rig | 6 | 3 | 3 | 2 | 2 |
| Assault chest rig | 8 | 4 | 4 | 3 | 3 |

These are first numbers, not tuned. `F4SE/Plugins/Rig_Layouts.txt` sets them, and can make any armor a rig. `tools/rig/build.py` writes that file and the plugin.

If no armor resolves from `Rig_Layouts.txt`, Rig logs a warning at startup and leaves aid and grenades unrestricted. With any valid layout, the usual pocket limits apply when no rig is worn.

## Older saves and layout changes

Version 3 stores each rig's built-in magazine and consumable counts. If a layout changes, added pouches move behind the new built-ins. Excess paid pouches go back to inventory on the next player update. A save made before that update keeps the pending returns.

Version 4 adds the ammo of each magazine pouch. Older saves start with standard ammo.

Versions 1 and 2 lack those counts. For the three shipped rigs the reader assumes the original layouts above. For custom rigs it uses the current layout. Surplus entries count as paid, up to the layout file's limit of 20 additions. An edited legacy layout can make the original split impossible to recover. Version 1 also lacks grenade data, so it starts with no added grenade pouches and one pocket grenade for a saved fight.

Version 3 remembers the last worn rig while in power armor. A missing rig or an older save starts with pocket limits until equipment can be checked outside power armor. A saved fight keeps its remaining supplies.

## The screen

H opens it, and so does H in the inventory panel. The key, the limits on aid and grenades, and the first rig are in the mod settings menu (MCM) under Rig, and changes apply when the pause menu closes. Left and right go through the pouches, up and down through what can go in one, E chooses, R takes an added pouch off. The mouse works too.

## Limits

- The number of grenades on the HUD is still all that are carried.
- A grenade that is dropped after one of its kind was thrown in the same fight counts as thrown.
- Every copy of a rig shares one setup, added pouches included.
- Two copies of the same gun with different attachments share their magazines, as in Magazines.
- Aid that a script uses for the player is not stopped, but it counts.

## How it works

It hooks the game's question whether an item may be equipped or used (function 332489, `+0x17A`), which the Pip-Boy, quick keys, container menu and inventory panel all ask, and the message for a refusal (`+0x1CF`). The Stimpak and RadAway buttons on the Pip-Boy's status page skip that question, so their two calls are hooked too (160867, `+0x458` and `+0x469`).

Field Inventory 0.21.11 can read the pending refusal with `Rig_PendingRefusal` before forwarding the HUD message. This keeps the same reason on the panel in either hook order.

Holding the throw key asks whether the player can throw now (150410, `+0xA8`), and the rig answers no once its grenades are used up.

Rig checks equipment again when combat starts. Magazines can also call `Rig_RefreshSlots` from the player update before filling a new pouch, whichever plugin runs first.

What is left on the rig is counted by how many of the item leave the inventory. The setups, what is left and whether a fight is on follow the save game.

`include/RigAPI.h` lets Magazines ask for a gun's number of magazines and their ammo, and the inventory panel open the screen or show the rig itself: it hands out the screen's data and takes its changes. The rig asks the inventory panel for the guns in the weapon slots (0.9.0 or newer), and Magazines which guns load without magazines (0.4.0 or newer). During player update, Field Inventory 0.21.11 or newer supplies just the slot and weapon IDs. Older versions still use the detailed call. Without the inventory panel or with its slots off, Magazines goes by its own ini.

Needs PrismaUI F4 and Address Library. The log is `Rig.log` in the F4SE log folder. `src/PrismaUI_F4_API.h` and the font are as in the [inventory panel](../../ui/field-inventory).
