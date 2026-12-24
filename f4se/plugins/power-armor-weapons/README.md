# Power Armor Weapons

Only someone in power armor can use the listed weapons. This covers the player, companions and human NPCs, each with its own switch. Super mutants, robots and creatures are exempt.

- **Player:** equipping one from the Pip-Boy, a favorite or a container is refused with the game's own message, "You must be in Power Armor to equip this." Leaving power armor with one in hand unequips it and shows "Heavy weapon has been unequipped." It stays in the inventory.
- **Companions and NPCs:** in combat they pick another weapon they carry. One with nothing else fights unarmed, so give placed enemies a second weapon if they can leave their armor. The trade menu refuses to equip one on a companion.
- Anything else that puts one in someone's hands, such as a script or an old save, is undone right after, at most once every two seconds per person, so that another mod that keeps equipping it can't start a fast loop.

## Settings

All three switches are on by default. Change them in MCM, or without MCM in `Data/MCM/Settings/PowerArmorWeapons.ini`:

```ini
[Restrict]
bPlayer=1
bCompanions=1
bNPCs=1
```

They are read when a save loads and when the pause menu closes. The shipped defaults are in `MCM/Config/PowerArmorWeapons/settings.ini`.

## Choose the weapons and races

Open `PowerArmorWeapons.esp` in xEdit. Don't renumber its two form lists or rename the file, because the DLL looks them up.

- `PowerArmorWeaponsList` (`800`): the restricted weapons. Add the base weapon; its legendary and modified versions are covered. The weapon records themselves are not changed, so nothing conflicts with balance patches.
- `PowerArmorWeaponsRaces` (`801`): the NPC races the rule applies to. Now humans, ghouls, both synth races and Nick Valentine's race. A race that isn't listed is exempt.

The list holds the rotary guns and heavy launchers in the modlist. Light launchers can be used on foot: the APW, the Enforcer, the M32 and the Handmade Rocket Rifle. The ESP is light and must load after its 10 masters.

## How it works

The game asks `ActorEquipManager::CanEquip` before the player equips anything from a menu. That function has a "must be in power armor" answer, but in 1.10.163 it gives it only for armor, so a keyword on the weapon can't do this. The DLL gives the same answer for listed weapons.

Combat AI doesn't use that function. It keeps a scored list of the weapons an NPC carries, and one function decides whether each is usable at that moment. The DLL hooks all five calls to it and answers no for a barred weapon. Nothing is removed from the inventory, and the answer changes as soon as the NPC enters or leaves power armor.

Equip events catch the rest. The game sends no usable event when someone leaves power armor: it swaps the visible race without a race change, so `TESSwitchRaceCompleteEvent` never fires. Instead, anyone holding a listed weapon is checked twice a second until they put it away. Nobody is checked otherwise.

Needs Address Library for F4SE Plugins. The log is `PowerArmorWeapons.log` in the F4SE log folder, and its first lines say whether the hooks went in and how many weapons are restricted.

## Credit

The idea of hooking the two calls to `CanEquip`, and where they are, came from [Native Equipment Condition](https://github.com/hxef/NativeEquipmentCondition) by hexef (GPL-3.0), which uses them to block broken items. Both places were then checked in the 1.10.163 executable.
