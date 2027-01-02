# Field Inventory

A test panel for a new inventory screen, drawn by [PrismaUI F4](https://www.nexusmods.com/fallout4/mods/105454). It also limits the player to a few weapon slots.

Test only: leave it out of the released list. The Pip-Boy and FallUI stay as they are, but Tab opens the panel instead.

- **Tab** opens it, and Escape or Tab closes it. This is whatever key the game's controls have for the Pip-Boy. Holding it still switches the light. On a gamepad the button keeps opening the Pip-Boy, because the panel has no gamepad controls.
- **P** opens the Pip-Boy, also from the panel. The game's own shortcuts to the map, quests and so on still work. From the panel the DLL presses the Pip-Boy key for the game once the game runs again. If the Pip-Boy sticks while opening, it is called off after four seconds and the controls come back. MCM has a page to change the key or to give Tab back to the Pip-Boy.
- **F11** opens and closes it too. The game is paused while it is open. Change this key in `F4SE/Plugins/FieldInventory.ini`, which is read when the game starts.
- Empty slots show a faint picture of a model: an AR-15, an AK, an M9, a combat knife, combat armor, fatigues and a frag grenade. The DLL draws them from the installed files (`src/Ghost.h`), and the list is `GHOSTS` in `models.js`. If a model isn't installed, the slot keeps a plain drawing.
- The item under the mouse is selected, in the list and in the equipment slots. The arrow keys work too.
- **E**, Enter or a double click equips or takes off the selected weapon or armor, and uses aid. The card shows what an aid item would do to you now. Notes and holotapes need the Pip-Boy.
- **Left and right** switch between the tabs Inventory, Status, Data, Codex, Map and Radio, and so does a click on their names. **Q** goes through the tabs inside one: Gear, Attachments and Rig in the inventory, Quests, Workshops and Stats in Data, and the four sections of the Codex. E follows a quest or stops following it, shows a workshop on the map, and turns a radio station on or off. Notes and the local map still need the Pip-Boy.
- **On the map**, drag to move and use the wheel to zoom. The arrow keys go from place to place, the nearest first. Filled icons are places you have visited, outlined ones are not visited yet, tilted squares are quests. E travels to the chosen place, after asking once more. M puts your marker under the mouse, or takes it away when the mouse is on it. The game's own rules for fast travel apply.
- **Inside a building**, the map page shows a floor plan with the ways out. L switches to the world map and back. It is drawn from the navmesh (`src/FloorPlan.h`), so it shows where people can walk. Only the parts you have been to are there (`src/Explored.h`): what is within 11 meters on foot of where you walked, up to closed doors. Dashes mark where it goes on. This follows the save game, and starts with version 0.8.0: buildings you explored before that start empty. Floors above and below yours are dimmer.
- **R** drops an item. For a stack it asks how many: left and right change that by 1, up and down by 10, A takes all. Quest items and keys can't be dropped.
- When the game or one of our plugins refuses to equip or use something, the panel shows why at the top. With Rig 0.3.4 or newer, its reason appears in either plugin order.
- **H**, or the tab Rig, shows the [rig](../../gunplay/rig), if that plugin is installed: left and right go from pouch to pouch, up and down through what can go into it, E chooses, R takes an added pouch off. The rig plugin keeps the rules (`Rig_State` and `Rig_Command`). A version without those opens its own screen instead.
- The panel looks like a handheld device (`panel.css`, `frame.png`). The Vault Boys and the map's icons are not part of this plugin: the DLL sends the game's own interface files, and `swf.js` reads the drawings out of them. So a mod that replaces those files changes them here too, and a file it can't read is left out.
- Damage and armor are the item's own numbers, attachments included, without perks. A gun's damage includes its standard round, not one picked with AmmoSwitch. Energy and other damage types have rows of their own, named like the ones on the game's cards. Range is in meters, at 70 game units each.
- Rows that Item Card Info adds to the game's cards, such as Strength, show here too. The panel asks its DLL for them, so a new row there needs no change here. That takes Item Card Info 0.6.0 or newer.
- The card names the mod an item comes from and its author, from the table that Item Card Info ships. The switch in Item Card Info's MCM page covers this too. Base game items show nothing.
- Attachments named "Standard" or "None" are not listed.
- Armor says "Damage Threshold", like the item cards do.

## Radial menu

Hold the key of the game's favorites (**Q** unless the player changed it), point with the mouse and let go. It is laid out after STALKER 2's and takes the place of the game's favorites (`src/Radial.cpp`, `radial.js`).

- **Slices:** both primaries, sidearm, melee, grenade and a Stimpak. Letting go without pointing at one does nothing.
- **Middle:** the chosen gun, its fire mode and its ammo. The key of Select Fire (N) switches the mode of the chosen gun, also of one that isn't in hand. With Magazines 0.8.0 the ammo key (B) picks what the next reload of the gun in hand brings, and the middle shows it. Otherwise the ammo is only shown.
- **Beside it:** the rig's consumable pouches, and the switches of Gun Lights. Their keys work without the menu too: **5** uses a Stimpak, **6** and up the pouches.
- Time runs at 20 % while it is open, for free. If Jet or Bullet Time already slows it, that speed stays. It uses the game's own slow time, which ends right before a save is made, because the game would write it into the save.
- The player can keep walking. The mouse turns the pointer instead of the view, and clicks fire nothing.
- It closes without a choice when a menu pauses the game, or a second after the key went quiet.
- MCM has the key, the speed and a switch for 5 and up. By default the key follows the game's controls, so it takes the place of the favorites wherever they are; it is read again after a load and when the pause menu closes. With another key both menus work, and with None the game's favorites are back. They are also there until the page has loaded, and with `bLimit=0`.
- Not on a gamepad.

It needs Rig 0.4.0, Select Fire 0.11.0, Gun Lights 0.2.0 and Magazines 0.7.0 for the parts they own (0.8.0 for the next magazine), and leaves out what is missing.

## Containers and vendors

Opening a container, a companion's things, a pocket or a vendor shows this page in place of the game's screen (`src/Transfer.cpp`, `transfer.js`). Yours is on the left, theirs on the right, the chosen item in the middle, compared with what you have equipped.

- **A click** or **E** moves the item, and asks how many of a stack. Shift takes one, Ctrl all. **T** equips, **R** takes everything of the tab that is open, **G** stores everything of which the container already has some, **F** searches, **S** or a click on a column sorts, **Q** goes to the other side. **Tab** or Escape closes.
- **With a vendor**, E puts the item into the trade or takes it back, **R** closes the trade and **X** clears it. The page doesn't let you spend caps you don't have. It asks before you accept less than your things are worth because the vendor is short, or leave with an open trade.
- The game's menu stays open behind the page, unseen, and moves the items with its own functions. So theft, weight limits, quest items and prices are the game's.
- PrismaUI closes the vendor menu when a page gets the keyboard. For half a second the menu ignores that message.
- On a gamepad the game's own screens are used. `bContainers=0` and `bVendors=0` in the ini do the same for the keyboard.
- Armor is shown on your character (`src/Figure.h`), except at a vendor and for power armor.
- If a message box opens, the page steps aside until it is answered.

## Weapon workbench

## Notes and holotapes

DATA > Notes lists the holotapes and paper notes the player carries (`src/Notes.cpp`). A note shows the game's own text. A recording or scene plays and stops with **E**, through the same calls the Pip-Boy makes. Games and terminal holotapes need the Pip-Boy's screen, and the page says so.

## Workbenches and crafting stations

The weapon bench shows the gun large, with its parts listed beside it, its numbers below and, while choosing a mod, what that mod needs. A click on a row or on the part of the gun swaps the list for that slot's mods, and the part under the mouse glows in the HUD color (a copy of its model with that glow, `Parts::Glow`). PrismaUI draws the gun over the page, so where each part shows is worked out from the model files (`Framed` and `OnScreen` in `src/Parts.h`, after PrismaUI's camera). PrismaUI loads the gun as a whole, so while a changed one loads the old one stays at its size.

The gun's picture is the game's own (`src/GameGun.cpp`): the game's bench menu keeps drawing the gun behind our page, so the DLL lays it flat into place and the page has a hole there. The DLL also works out which part shows at each spot (`src/PartMap.h`), so that the mouse finds the part it is on. Home changes to PrismaUI's picture and back; `iGunPicture` in `[Trial]` of `FieldInventory.ini` sets which comes first. The other pages still use PrismaUI's.

Switches in `[Workbench]` of `FieldInventory.ini`: `bWeapons`, `bArmor`, `bPowerArmor`, `bRecipes` (chemistry, cooking and other stations that list things to make) are on. `bRobots` is off: the robot page doesn't follow the chosen slot and draws the robot in loose pieces. With one on, that station opens `bench.html` over the game's own menu, which keeps running hidden and keeps every rule: which mods fit, perks, materials, building. `src/Bench.cpp` reads that menu's lists and calls the functions its own page calls. **P** shows the game's menu instead, for scrapping and renaming, and **R** repairs a piece of power armor. `bOpenStanding` (off, a trial) opens weapon, armor and crafting stations without sitting down, so that leaving is quick: the DLL takes over the bench's activation and calls the game's `ShowCraftingMenu`. P then leaves.

At the weapon bench, parts that don't go with the gun's other parts are left out of the list, with a count of how many. Which pairs don't go together is read from `Data\F4SE\Plugins\FieldInventory\fit\*.json`, so the mod that adds the parts can ship its own file: `{"misfits":[["Plugin.esp|0x810","Other.esp|0x811"]]}`. The armor bench works like the weapon bench, with the armor on the left. **Tab** from the parts lists the guns or armor, where the one under the mouse or the arrows is shown, **E** or a click opens it, and **Tab** again leaves. At the other stations **Tab** leaves from anywhere and Escape goes back a step. Leaving waits until the player has finished sitting down to the bench.

Armor stands on the player's body and power armor on its frame, put together from the model files the game would load (`src/Figure.cpp`). Until a model is there, or without one, the page shows a drawing (`figures.js`).

## Attachments

**A** on a gun, or the tab Attachments, opens its attachments: sights, muzzle, magazine and rail parts such as foregrips, lasers and lights. Of the muzzle parts only suppressors are changed here. Everything else stays at the workbench. The page lists what the player carries for each place, with what it changes. **E** puts a part on or takes one off, left and right step through the guns in the weapon slots, **A** goes back.

- Only parts in the bag can go on, and what comes off goes into the bag. If a mount comes off, what sat on it does too.
- A part comes off without another in its place only if the gun has a "None" for that place, or is made without a part there.
- A part that has no item can't come off here, because it would be lost. A part named "None" and the ones the gun is made with cost nothing.
- Locked in combat. The gun keeps its loaded rounds, also with a new magazine, so a swap is no free reload. What a smaller one can't hold is loose ammo again. An empty gun gets one round, because the game takes the ammo off a gun that is filled with none.
- The gun keeps its weapon slot.

There is no list of guns or parts. What a part is comes from the editor ID of its attachment point, so parts can be renamed (`src/AttachPoints.h`). Three things still go by the name: "None" and "No ..." stand for an empty place, on points that hold a bit of everything a light, laser, bipod or foregrip has to say so, and one gun's rail parts called "Stock" or "... Barrel" stay at the bench. Whether it fits is the workbench's own check (509890). `src/Attachments.cpp` then does what the workbench does: put the gun away (1292493), change that one copy (1354005 with `ModifyModDataFunctor`), take it in hand again (988029). The script function `AttachModToInventoryItem` isn't used, because it refuses if there are two of the gun.

## Adjustable stocks

`Data\F4SE\Plugins\FieldInventory\lengths.json` names the weapon mods that are one stock at different lengths. The weapon bench lists each such stock once, with a length picker under it (left and right arrows, or a click). Read when the game starts.

## Codex

An encyclopedia with four sections: Bestiary, Weapons, Armor and Ammo. An enemy gets its page with the player's first kill of it, a gun, armor or round when it is first picked up or carried. **A** and **D** go through an entry's variants, **F** opens a search, which takes the letter keys until Enter or Escape.

- The numbers of guns, armor and rounds are the ones the game has now (`src/Codex.cpp`), a gun's with its standard parts. Those of enemies, who carries what, and which NPC belongs to which page are in `codexdata.js`. [tools/codex](../../../../tools/codex) makes that file; run it again after a change to enemies, their gear or the leveled lists.
- "Hits to kill" and "gets through" use the rule of the [damage threshold](../../gunplay/damage-threshold) plugin, with the rounds the player has found.
- **People write the texts, never an AI.** They go into `codextext.js`. An entry without one shows its numbers alone.
- Kills and finds follow the save game. They count from the first game with this version. Only the player's own kills count, not a companion's.
- `bShowAll=1` under `[Codex]` in the ini opens every page, for testing and for writing.
- Mr. Handy, Mr. Gutsy and the Mechanist's robots have no picture, because the game builds them from parts.

## Weapon slots

You can use two primaries, a sidearm, a small melee weapon and a throwable. Everything else in the backpack is loot, limited only by weight. `bLimit=0` in the ini turns the limit off.

- **In the panel**, E draws a weapon and gives it a slot. If all its slots are taken, the weapon in hand gives way, or else the first slot does. **2** and **3** put a gun in primary slot 1 or 2 without drawing it (the slots' own keys, see below), and **X** empties a slot.
- **The Pip-Boy, quick keys and containers** can only equip what has a slot. Outside combat, a weapon takes a free slot by itself; when there is none, the game says so and equips nothing.
- **Favorites:** the key of a favorite that is already on takes it off. This replaces ToggleEquip, which has to be off.
- **Weapon keys:** in the game, **1** draws the sidearm, **2** and **3** the primaries and **4** the melee weapon. The same key again puts it away, except during a reload. MCM changes them. A favorite on one of these keys gives way; the other favorites work as before. With `bLimit=0` there are no slots, so all keys go to the favorites again.
- **In combat** the slots are locked. Weapons in them can be drawn and put away, others can't be used.
- **Sidearms** are flagged one by one, with the keyword `IronMan_Sidearm` (000900 in `WeaponBalance.esp`). While that record is missing, `F4SE/Plugins/FieldInventory_Sidearms.txt` is used instead. A full-auto receiver or a rifle stock turns a sidearm into a primary.
- **Every other gun and two-handed melee weapon** is a primary.
- A slot remembers the gun and its attachments. Changing the gun at a workbench empties its slot, and the changed gun takes it again when you equip it.
- A refused equip leaves the slots unchanged. The panel replaces a weapon only after the game accepts the new one. Other menus fill free slots when the weapon is equipped. The slots are saved with the game. Only the player is limited.
- Scripts that equip a weapon directly are not stopped. The log says when a weapon is equipped without a slot.

Rig 0.3.4 uses `FieldInventory_GunSlotIDs` during the player update to match carried stacks without reading names, ammo or capacities. The detailed `FieldInventory_GunSlots` call remains available. Both calls borrow inventory data under locks. See `include/GunSlotsAPI.h` for allowed callers and callback rules.

## How it works

The DLL lists each stack in the player's inventory as one row and sends the rows to the page as JSON. A row stands for one stack, so two copies with different attachments are two rows. To equip, use or drop, the DLL looks up where that stack is now and calls the functions that the Pip-Boy uses, which make the game's own checks and show its messages. Before armor goes on, it takes off whatever is worn in the same body slots, because the game misses that while the panel has it paused.

| Address ID (1.10.163) | What it is |
| --- | --- |
| 332489 | Equip or unequip a stack by inventory handle, or use an aid item. Called from the Pip-Boy's item code (591762) and `FavoritesManager::UseQuickkeyItem` (303130) |
| 332489 + 17A | In there, the question whether the item may be equipped. The slot rules answer here. Power Armor Weapons hooks the same call, and each passes the question on to the other |
| 332489 + 1CF | In there, the general "can't equip" message, replaced by ours when a slot is the reason |
| 181358 + 23F | `PipboyHandler::OnButtonEvent`, where it opens the Pip-Boy after a short press. The panel opens here instead. Terminals, holotapes and scripts don't come through here |
| `FavoritesManager::ShouldHandleEvent` | Decides whether a favorite may be used now (not in menus, scenes or while controls are off). The weapon keys ask it too. They have a handler of their own at the front of `MenuControls`, because FavoritesMenuEx switches the game's off |
| 311743 | Drop part of a stack, as the Pip-Boy's drop command (932935) does. It refuses quest items and keys with the game's messages |
| 1178971 | `PipboyDataManager`, the data behind the Pip-Boy's pages, once made for the phone app too. Status, Quests and Radio read it (`src/PipboyData.h`) |
| 306798 | Follow a quest or stop, by form ID, instance and type, as the phone app's command does |
| 1093703, 965207, 1334995, 32378 | Vtables of the phone app's commands `ToggleRadioStationCommand`, `FastTravelCommand`, `SetCustomMapMarkerCommand` and `RemoveCustomMapMarkerCommand`. The fourth function runs the command. Its values are at +28: the station's or the place's number in the Pip-Boy data (`PipboyValue::m_id`; a marker's form ID does nothing), or x, y and whether it is the local map |
| 1375091 | Load a texture. PrismaUI uses it too |
| 948534, 1214840 | Get and give back an inventory handle. Used as in 461874 |

All were checked in the 1.10.163 disassembly.

The first time a page is opened in a session, the DLL writes the Pip-Boy data behind it to `FieldInventory-<name>.json` next to the log.

The map's picture is the game's own, named in the Pip-Boy data. PrismaUI can't draw it from there, so the DLL reads it back from the graphics card, colors it like the HUD and sends it to the page as a JPEG, once for each world and session.

The page is plain HTML and JavaScript in `data/FieldInventory/PrismaUI_F4/views/FieldInventory/`. PrismaUI can also draw the item's 3D model from the model files of the weapon and its attachments; if that fails, a drawing stays.

PrismaUI joins the parts of a gun itself, but keeps each part's own position, which the game drops when it attaches the part, and leaves out base models without a shape. About a hundred guns had a part in the wrong place because of that, the G3 most visibly. So the DLL reads the attachment points, works out where the game puts each part (`src/Parts.h`), and gives PrismaUI one extra model with nothing to see that offers exactly those places. These files are about 1 KB each and go to `Data/Meshes/FieldInventory` (MO2's overwrite folder), one for each arrangement of parts; deleting them is safe.

PrismaUI ignores the palettes that color some of the game's own guns, such as the 10mm pistol, so those would come out nearly white. So the DLL has the graphics card color the texture the way the game does, once (`src/Bake.cpp`), and tells PrismaUI to use a copy of the material with that texture (`src/Palette.h`). The copies go to `Data/Textures/FieldInventory` and `Data/Materials/FieldInventory` (MO2's overwrite folder), up to 6 MB for each texture. Delete them after changing the texture mods of such a gun. If a copy can't be made, the panel shows the gun darker instead.

An item's records can put other materials in place of the ones its models name: paint, or the sights of the fitted barrel. The page sends the form IDs of those records along with the model files, and the DLL gives PrismaUI the final materials. Some guns, such as the M4A1, carry the sights of every barrel and hide the wrong ones with a see-through texture. PrismaUI ignores that setting of a material, so the DLL stores a copy of the model with those shapes marked as hidden, in `Data/Meshes/FieldInventory`.

PrismaUI works on models only in frames where the page changed. The page therefore keeps changing one invisible element until all its models are done; without that, a model can wait until the mouse moves.

PrismaUI draws models without smoothing their edges, at 512 pixels by default. `F4SE/Plugins/PrismaUI_ModelPreview.ini` raises that to 1400, twice the size a gun has on a 4K screen, so that shrinking it smooths the edges. The setting applies to every PrismaUI panel.

Needs PrismaUI F4 and Address Library for F4SE Plugins. Without PrismaUI the panel stays off and the log says so. The log is `FieldInventory.log` in the F4SE log folder; page errors go there too.

`src/PrismaUI_F4_API.h` is PrismaUI's own header, unchanged, which its authors offer for copying into other projects. The font is Roboto Condensed, under the license in `fonts/OFL.txt`. It is built into `fonts.css`, because PrismaUI 2.2.1.4 never loaded it as a separate file in the game.
