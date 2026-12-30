# Power Armor Weapons

Heavy weapons can only be used in power armor, and guns made for human hands can't be used in it. This covers the player, companions and human NPCs, each with its own switch for each rule. Super mutants, robots and creatures are exempt.

- **Player:** equipping one from the Pip-Boy, a favorite or a container is refused with the game's own message, "You must be in Power Armor to equip this." Leaving power armor with one in hand unequips it and shows "Heavy weapon has been unequipped." It stays in the inventory.
- **Companions and NPCs:** in combat they pick another weapon they carry. One with nothing else fights unarmed, so give placed enemies a second weapon if they can leave their armor. The trade menu refuses to equip one on a companion.
- Anything else that puts one in someone's hands, such as a script or an old save, is undone right after, at most once every two seconds per person, so that another mod that keeps equipping it can't start a fast loop.

### Small guns in power armor

- **Player:** equipping one in power armor is refused with the game's own message, "You cannot equip this while in Power Armor." Entering power armor with one in hand unequips it. Fists, melee weapons and grenades are always allowed.
- **Companions and NPCs:** they pick a bigger gun if they carry one and have ammo for it. Without one they keep the small gun, because otherwise they would fight with their fists. So give a power armor soldier a bigger gun.

### Sneaking

In power armor only half of the player's Sneak skill counts when somebody looks for them. A torso with the Stealth Boy upgrade keeps all of it. This does the same as the mod [No Sneaking in Power Armor](https://www.nexusmods.com/fallout4/mods/75430) by bp42s, whose idea it is, without a perk or a script. The code is our own.

## Settings

All six switches are on by default. Change them in MCM, or without MCM in `Data/MCM/Settings/PowerArmorWeapons.ini`:

```ini
[Restrict]
bPlayer=1
bCompanions=1
bNPCs=1

[SmallGuns]
bPlayer=1
bCompanions=1
bNPCs=1

[Sneaking]
iPercent=50
```

They are read when a save loads and when the pause menu closes. The shipped defaults are in `MCM/Config/PowerArmorWeapons/settings.ini`.

## Choose the weapons and races

Open `PowerArmorWeapons.esp` in xEdit. Don't renumber its two form lists or rename the file, because the DLL looks them up.

- `PowerArmorWeaponsList` (`800`): the restricted weapons. Add the base weapon; its legendary and modified versions are covered. The weapon records themselves are not changed, so nothing conflicts with balance patches.
- `PowerArmorWeaponsRaces` (`801`): the NPC races the rule applies to. Now humans, ghouls, both synth races and Nick Valentine's race. A race that isn't listed is exempt.

The list holds the rotary guns and heavy launchers in the modlist. Light launchers can be used on foot: the APW, the Enforcer, the M32 and the Handmade Rocket Rifle. The ESP is light and must load after its 10 masters.

### Small guns

`F4SE/Plugins/PowerArmorWeapons_SmallGuns.txt` says which guns are too small for power armor. It names whole families from `IronMan_GunFamilies.txt` (in the GunFamilies folder, made by `tools/gun-families`): pistols, submachine guns, rifles and shotguns. A gun with a line of its own can be `big`, `small` or `small pistol`, which is small unless a stock makes it a rifle. The game's laser, plasma and Institute guns are such pistols; for NPCs they always count as big. Light machine guns, anti-materiel rifles, energy rifles, Gauss rifles (including the Handmade Gauss Rifle), flamers and launchers can be used.

After adding gun mods, run `tools/power-armor-guns/scan.py`. It lists the guns without a family and those that fire big rounds, and what everyone who starts in power armor carries. `give_lmgs.py` in the same folder gives light machine guns to the five named characters who sit in a suit with only small guns; its output is `IronManPowerArmor.esp`.

## How it works

The game asks `ActorEquipManager::CanEquip` before the player equips anything from a menu. That function has answers for "must be in power armor" and "not in power armor", but in 1.10.163 it gives them only for armor, so a keyword on the weapon can't do this. The DLL gives the same answers for listed weapons.

Combat AI doesn't use that function. It keeps a scored list of the weapons an NPC carries, and one function decides whether each is usable at that moment. The DLL hooks all five calls to it and answers no for a barred weapon. Nothing is removed from the inventory, and the answer changes as soon as the NPC enters or leaves power armor.

Equip events catch the rest. The game sends no usable event when someone leaves power armor: it swaps the visible race without a race change, so `TESSwitchRaceCompleteEvent` never fires. Instead, anyone holding a listed weapon or a small gun is checked twice a second until they put it away. Nobody is checked otherwise.

For sneaking, the DLL changes the player's Sneak skill right after perks have, each time detection asks for it. What the player wears is checked twice a second.

Needs Address Library for F4SE Plugins. The log is `PowerArmorWeapons.log` in the F4SE log folder, and its first lines say whether the hooks went in and how many weapons are restricted.

## Credit

The idea of hooking the two calls to `CanEquip`, and where they are, came from [Native Equipment Condition](https://github.com/hxef/NativeEquipmentCondition) by hexef (GPL-3.0), which uses them to block broken items. Both places were then checked in the 1.10.163 executable.
