# Select Fire

One key switches the gun in hand between semi-auto, burst and full auto, or between semi-auto and two speeds of full auto. The installed receiver decides which of them the gun has.

- **N** switches the mode. The selector on the ammo counter shows it, or a message if the selector is off.
- For a gun with more than one mode, the ammo counter shows a fire selector left of the rounds in it. The lever points up at one bullet for semi-auto or down at five for full auto, and the other marks are dimmed. A burst is two or three bullets with a line under them, or the number of rounds if it is any other. On a gun with all three modes it sits in the middle. A gun with one mode shows nothing.
- In burst, one pull of the trigger fires 3 rounds, or as many as the receiver says, whether it is tapped or held. Letting go early doesn't cut it short; an empty magazine or a reload does.
- A gun listed in `F4SE/Plugins/SelectFire_BurstRates.txt` fires its bursts that many times as fast as its full auto.
- A gun listed in `F4SE/Plugins/SelectFire_FastAutoRates.txt` has a second, faster full auto, that many times as fast as its own speed. With the full auto keyword and no burst, the key goes semi-auto, slow, fast. With neither keyword and an automatic receiver, it goes between slow and fast only. The fast one has two chevrons on the ammo counter.
- Switching requires a select fire receiver unless an automatic gun is listed in `SelectFire_FastAutoRates.txt`, which lets it switch between two full auto speeds. Any other gun shows "This gun has one fire mode".
- A gun starts in full auto if its receiver has it, otherwise in burst, unless the receiver leaves it in semi-auto. The mode you pick is remembered per type of gun, not per copy, and is stored in the F4SE save file.
- The key does nothing while the gun is holstered, firing (for the whole burst) or reloading, or while the game is paused.
- Switching plays a fire selector click. A press that changes nothing is silent.
- It only applies to the player. NPCs keep each gun's own mode.

The click is a sound record of an installed gun, so this mod holds no audio of its own. `sSwitchSound` lists the records to try, as `plugin|record in hex`, and the first one in the game is used. Leave it empty for no sound.

Change the key or the sound, or turn the selector off with `bShowModes=0`, in `F4SE/Plugins/SelectFire.ini`. It is read when the game starts.

## Choose the receivers

`SelectFire.esp` has a keyword for each mode. A receiver (its `OMOD` record) adds them to the gun with a Keywords/ADD property:

| Receiver | `802` IronMan_SelectFullAuto | `803` IronMan_SelectBurst |
| --- | --- | --- |
| Semi | | |
| Select, full auto | yes | |
| Select, burst | | yes |
| Select, both | yes | yes |

Every select receiver also needs the Automatic flag and the sound keyword `Fallout4.esm` `0A191C`, burst ones too, because a burst is the gun's automatic fire cut off after a few rounds.

A burst has 3 rounds. For another length, the receiver adds one more keyword next to `803`: `810` plus the number of rounds, from `812` IronMan_BurstRounds2 to `81F` IronMan_BurstRounds15. If a gun has several, the lowest counts.

A gun with neither `802` nor `803` has one fire mode unless it qualifies for the two full auto speeds above. Don't rename the file or renumber the keywords: the DLL and the receivers refer to them.

## How it works

Each gun with parts has its own copy of the weapon data. The game reads the automatic flag in that copy at every trigger pull to choose between its single and automatic fire actions. The DLL changes that flag, and the keyword that automatic receivers add for the fire sound. The game picks the fire sound when a gun is equipped, so the DLL has it pick again after each switch. Otherwise a single shot would start the automatic loop.

Burst fire is the player's finger, played by the DLL. The game's `AttackBlockHandler` starts automatic fire when the button goes down and ends it when it comes up. In burst mode the DLL keeps the button from it: after the last shot it gets a release, and until then it doesn't hear of one. Shots are counted at the `weaponFire` animation event, where one too many is held back if the gun is faster than the release. The rules are in `src/Burst.h` and are tested without the game.

In semi-auto, the DLL lets one round through for each pull of the trigger. Now and then, after a switch from full auto, the MP5 got stuck asking for two at every pull, also after a reload. The cause isn't known. The log says `held back a second round` each time. Guns that go on firing in semi-auto while the trigger is held, and gamepads, are left out.

Throwing a grenade or a mine sends the same `weaponFire` event as a shot. The DLL works out which equip slot the event is for, as the game's own handler does, and leaves every slot but the gun's alone. The log says `left alone a shot that isn't the gun's`.

Equipping a gun or changing its parts can bring back the receiver's own mode, so the DLL hooks one call in `AIProcess::SetEquippedItem` and puts the remembered mode back right after. `AmmoSwitch.dll` hooks the same call. Each keeps the target it found and calls it, so they work in either order.

The selector is drawn into the HUD's ammo counter while the game runs, with the code in `shared/AmmoCounter.h` that the Magazines plugin uses too. `HUDMenu.swf` isn't changed.

Other plugins can show and switch the mode of a carried gun, see `include/SelectFireAPI.h`. The radial menu in Field Inventory does.

## Limits

- **Fire rate changes only for listed guns, and only in burst.** The speed is that of the firing animation, so the animation, its camera shake and the rounds a minute all scale together. The fire sound is a loop that doesn't.
- **Semi-auto has the gun's speed**, as automatic receivers set it.
- **Burst needs automatic animations.** A burst has the speed, sound and animation of the gun's full auto.
- **NPCs and VATS** fire a gun with a burst receiver as full auto.
- **Damage and recoil bonuses** on a receiver stay as they are in every mode.
- **The selector's place** was chosen for FallUI's default HUD layout. It follows the counter if a layout moves it.
- **Borrowed sounds.** A few guns have no single shot sound of their own, like the HK UMP, the Bren and the submachine gun. In semi-auto they use the Combat Rifle's shot, or the suppressed 10mm pistol's with a suppressor.
- A gun with no parts at all can't switch.

Needs Address Library for F4SE Plugins. The log is `SelectFire.log` in the F4SE log folder. It says "ready" once the keywords are found, and each switch adds a line.
