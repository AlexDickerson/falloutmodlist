# Select Fire

One key switches the gun in hand between semi-auto and full auto. There is no burst mode.

- **N** switches the mode. The selector on the ammo counter shows it, or a message if the selector is off.
- For a gun with both modes, the ammo counter shows a fire selector left of the rounds in it. The lever points up at one bullet for semi-auto or down at three for full auto, and the other mark is dimmed. A gun with one mode shows nothing.
- A gun can switch only while one of the parts on the list is installed, usually an automatic receiver. Any other gun shows "This gun has one fire mode".
- A gun starts in the mode its receiver gives it. The mode you pick is remembered per type of gun, not per copy, and is stored in the F4SE save file.
- The key does nothing while the gun is holstered, firing or reloading, or while the game is paused.
- It only applies to the player. NPCs keep each gun's own mode.

Change the key, or turn the selector off with `bShowModes=0`, in `F4SE/Plugins/SelectFire.ini`. It is read when the game starts.

## Choose the receivers

Open `SelectFire.esp` in xEdit. Don't rename the file or renumber `IronMan_SelectFireReceivers` (`801`), because the DLL looks them up.

Add a receiver (its `OMOD` record) to that form list to make guns that have it installed select fire, or remove it to stop that. The receiver records themselves are not changed, so nothing conflicts with `AttachmentBalance.esp`.

The list has 667 parts: the ones that make a gun automatic, for the 226 guns that should have both modes. 144 of those guns have one in their default build. The rest, like the 10mm pistol, need an automatic receiver first. Some guns set automatic fire on a barrel, magazine or selector, so a few parts are not receivers. A listed part works on every gun it fits.

The ESP is light and has 91 masters, one for each file a listed part comes from. Before removing one of those mods, remove its parts here and clean the masters, as with `WeaponBalance.esp`.

## How it works

Each gun with parts has its own copy of the weapon data. The game reads the automatic flag in that copy at every trigger pull to choose between its single and automatic fire actions. The DLL changes that flag, and the keyword that automatic receivers add for the fire sound. The game picks the fire sound when a gun is equipped, so the DLL has it pick again after each switch. Otherwise a single shot would start the automatic loop.

The installed parts are read from the gun's stack in the player's inventory.

Equipping a gun or changing its parts can bring back the receiver's own mode, so the DLL hooks one call in `AIProcess::SetEquippedItem` and puts the remembered mode back right after. `AmmoSwitch.dll` hooks the same call. Each keeps the target it found and calls it, so they work in either order.

The selector is drawn into the HUD's ammo counter while the game runs, with the code in `shared/AmmoCounter.h` that the Magazines plugin uses too. `HUDMenu.swf` isn't changed.

## Limits

- **Fire rate doesn't change with the mode.** Automatic receivers set the gun's speed, and it stays the same in semi-auto.
- **Damage and recoil bonuses** on a receiver stay as they are in both modes.
- **The selector's place** was chosen for FallUI's default HUD layout. It follows the counter if a layout moves it.
- **Borrowed sounds.** A few guns have no single shot sound of their own, like the HK UMP, the Bren and the submachine gun. In semi-auto they use the Combat Rifle's shot, or the suppressed 10mm pistol's with a suppressor.
- A gun with no parts at all can't switch.

Needs Address Library for F4SE Plugins. The log is `SelectFire.log` in the F4SE log folder. Its first lines say how many parts were loaded, and each switch adds a line.
