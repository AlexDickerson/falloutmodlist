# Weapon Strength

Guns need Strength. Someone too weak can still use any gun, but it kicks, spreads and sways more. Spare Strength steadies it a little. Only the player is affected.

| Gun | Strength |
| --- | --- |
| Pistols for light rounds, energy pistols | 2 |
| SMGs | 3 |
| 5.56 rifles, AKs, energy rifles, magnum pistols | 4 |
| Bolt and lever actions, shotguns | 5 |
| Full-power semi-autos | 6 |
| Light machine guns | 7 |
| .50 and larger rifles, miniguns, launchers | 8 |

Each missing point adds more than the one before it:

| Missing | Recoil from the hip | Recoil while aiming | Spread | Sway to each side |
| --- | --- | --- | --- | --- |
| 1 | +35% | +60% | +20% | 0.4° |
| 2 | +88% | +150% | +50% | 1.0° |
| 3 | +158% | +270% | +90% | 1.8° |
| 4 | +245% | +420% | +140% | 2.8° |
| 5 or more | +350% | +600% | +200% | 4.0° |

- At 100 m, 1° is about 1.7 m.
- Sway is halved while crouched. It only applies while aiming, with iron sights and every kind of scope. Holding breath doesn't stop it.
- Recoil grows more while aiming, because an aimed gun kicks less to begin with and stays easy to control.
- Spread also widens a shotgun's pattern.
- Spare points take 6, 10, 12 and 13% off recoil and the game's own scope sway, and never more than 15%. The game only sways in scopes with a full-screen overlay.
- Chems and gear that raise Strength count at once. In power armor Strength counts as at least 11.
- Damage, reloading, melee and thrown weapons don't change.

A message says when you take out a gun you are too weak for. The item card shows the Strength needed through [item-card-info](../../ui/item-card-info).

## Sights

Every gun holds its sights still while you stand and aim, so any sway comes from being too weak. Without this, it depends on the gun's aiming animation: the M4A1s hold one pose, the M16A2 moves by 0.3° and the Staccato P 2011 by 1.9°. Of 264 guns, 87 are still, 121 move and 56 couldn't be measured.

Checked in the game with the setting on and off: the M4A1, M16A2 and Staccato, a BAR and an MG 34 in power armor, and first shots and bursts. [still_sights.py](../../../../tools/game-checks/extra/still_sights.py) repeats the check.

- `bSteady` under `[Sights]` turns it off.
- `fIdleSway` gives every gun the same sway instead, in degrees to each side. 0.15 is about what the M16A2 had.
- Moving, turning and firing look as before. So do the hip pose, third person and other people.
- The game's own sway in overlay scopes stays.

## Aim

Two changes to the aim models of all playable guns, for everyone who holds them. They replace the RobCo Patcher files of Sighted Weapon Accuracy Fix and No Automatic Recoil Adjustment.

- **Recoil stays.** The game no longer brings the gun back to where it pointed before the shot. `bKeepRecoil` under `[Aim]` turns it off.
- **Less spread while aiming.** 10% of the spread from the hip, where the game has 40% for most guns (`fAimedSpread`). Shotguns, heavy guns and energy weapons keep their own.

They are set once when the game starts, so changes need a restart. Attachments still change these numbers.

## Settings

The Weapon Strength page in MCM sets every number above. Changes apply when the pause menu closes, except those under Aim. MCM keeps them in `Data\MCM\Settings\WeaponStrength.ini`, which also works without MCM. The shipped defaults are in `MCM\Config\WeaponStrength\settings.ini`.

## Perks and rounds

`WeaponStrength.esp` has four form lists to edit in xEdit. Don't rename the file or renumber the lists, because the DLL looks them up.

| List | Holds |
| --- | --- |
| `IronMan_StrengthHeavyAmmo` (`800`) | Rounds that make a gun heavy: .50, 20mm, .408 and the like |
| `IronMan_StrengthMagnumAmmo` (`801`) | Rounds that make a pistol a magnum |
| `IronMan_StrengthPerksAllGuns` (`802`) | Perks that lower the requirement of every gun by 1 per rank. Empty |
| `IronMan_StrengthPerksLongGuns` (`803`) | The same for everything but pistols and SMGs. Empty |

A perk in a list needs no effect of its own.

The type of a gun comes from `IronMan_GunFamilies.txt`, which ships in the `GunFamilies` folder with [bullet-time](../bullet-time). Guns that aren't in it, mostly energy weapons and launchers, go by the game's heavy gun and rifle keywords. The round in the gun counts, so a pistol switched to 5.56 AP by [ammo-switch](../ammo-switch) counts as light until that round is in list `801`.

## How it works

Checked in a disassembly of 1.10.163. There are no scripts.

- **Recoil:** `TESObjectWEAP::Fire` calls one function that adds the kick of a shot. The plugin scales what it adds, and the game's 5° limit with it, so long bursts are affected too.
- **Spread:** all three callers of the function that gives the cone of fire get a scaled result, so the crosshair shows it.
- **Sway:** the game's sway only exists in overlay scopes and has a fixed maximum. So the plugin turns the aim itself, in `Actor::ModifyMovementData`, where recoil goes too. It is a real change of aim, and it returns to where it started.

- **Sights:** the plugin draws the first pose of the animation `WPNIdleSighted`, for the player's first person body only. The animation itself keeps running, so nothing that waits for it changes, and no animation file is edited.

`WeaponStrength.log` in the F4SE log folder has a line whenever the gun, your Strength or the requirement changes, and one when sway starts.

Needs Address Library for F4SE Plugins, Far Harbor, Nuka-World, Munitions and its Advanced Calibers add-on.
