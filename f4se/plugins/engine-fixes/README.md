# Engine Fixes

Small changes to the game that fit in no other plugin. Each has its own switch, so a problem with one doesn't cost the others. Most replace closed source mods, which have to be off.

| Switch | Does | Instead of |
| --- | --- | --- |
| `bLockpickAngle` | A new lockpick starts at the angle where the last one broke | Remember Lockpick Angle |
| `bReloadAndView` | The view can't be changed during a reload, and a reload never starts again because of it | Reload Fix |
| `bOutfitRedress` | NPCs keep their clothes when items enter or leave their inventory | Outfit ReDress Fix |
| `bStrayHits` | Neutral people count as friends when the player hits them, so they forgive a few hits during a fight. Animals and creatures don't | Simple Offence Suppression |
| `bCompanionCollision` | The player walks through companions. Others still bump into them | Disable Companion Collision |
| `bGreetings` | People greet the player only if the player looks towards them | To Your Face |
| `bSilentPlayer` | The player's lines have no voice and take no time | Silent Protagonist |
| `bCompanionCarryWeight` | FallUI shows how much a companion can really carry, not a fixed 150 | FallUI Companion Carryweight Fix |
| `bScopeZoom` | A gun aimed through a high zoom without an overlay stays upright. | |
| `bZoomSensitivity` | While aiming, turning follows how much the sight or scope magnifies, scope lenses included. | |
| `bGunView` | The gun, the arms and the Pip-Boy have their own field of view, 80 degrees | Simple FOV Slider |
| `bCraftingHighlight` | No glow on items at workbenches, only an outline on power armor and robots | Crafting Highlight Fix |
| `bPreviewHighlight` | No glow on items in containers and at vendors | Crafting Highlight Fix |
| `bInteriorFog` | No fog in interiors, those of mods included | No Interior Fog |
| `bCreationClub` | No Creation Club entry in the main menu | CCCleaner |
| `bMessageOfTheDay` | No message of the day in the main menu | CCCleaner |
| `bPipboyMusic` | The Pip-Boy doesn't receive Diamond City Radio, Classical Radio, Radio Freedom and Nuka-World Radio. Radios in the world still play them | nothing, it's our own |
| `bStationsOnAir` | Diamond City Radio and Classical Radio broadcast from the start of a game, also without the main quest | nothing, it's our own |
| `bLateReload` | A reload fills the gun also when the gun mod's animation only says so on its last step | nothing, it's our own |
| `bReloadEnd` | A shot right at the end of a shell by shell reload no longer leaves the next reloads playing in full | nothing, it's our own |
| `bLastShell` | Firing during the pump after an empty reload of the Remington 870 no longer leaves the sixth shell out | nothing, it's our own |
| `bHidePipboy` | The Pip-Boy shows on the arm only while its menu is in use. It stays equipped | nothing, it's our own |
| `bWetMaterialCrash` | The game no longer damages its memory for a material with wet screen space reflections and no environment map | A bug of the game, no mod |
| `bAnimationSets` | Room for about 370 sets of animations instead of 127. With more, the game crashes | JOURNALISM. Never use both |
| `bTextureUploads` | Textures no longer get each other's data when many load at once, which could crash the graphics driver | A bug of the game, no mod |
| `bRimLight` | A faint light along the edges of people and things | Customizable Character Rim Lighting |
| `bWorkshopHighlight` | No flash when the workshop highlights an object | Workshop Highlight Fix |
| `bLowerGun` | In first person and out of combat, a gun not used for 3 seconds is lowered | Automatically Lowered Weapons |
| `bLeftoverBench` | Leaving a workbench never leaves the player stuck with a blurred view, and a save made while stuck gets its Pip-Boy back | nothing, it's our own |

All are on. Change them in MCM, or without MCM in `Data/MCM/Settings/EngineFixes.ini`, and restart the game (only `iZoomSensitivity` needs no restart). `[Greetings]` also has `iAngle`, how many degrees off the player may look, and `iDistance`, from how far away people greet. `[View]` has `iGun`, the field of view of the gun, and `iZoomSensitivity`, in percent.

## How it works

Before it changes an instruction, the plugin compares it with the one in 1.10.163. If it differs, that fix stays off and `EngineFixes.log` says `not possible`, which also happens if the mod it replaces is still on. The addresses were checked in the disassembly.

- **Outfits**. At F4SE post-load, skip this fix if Outfit-ReDress-Fix.dll or its registered plugin is present. Otherwise check the E9 tail jump at Actor::RedressIfNeeded + 0x29 (ID 323782) still goes to AIProcess::Set3DUpdateFlag (ID 236542). In the 1.10.163 executable, the displacement at RVA 0xDB7DB9 is +0xBCB62, giving 0xE74920 after the five-byte instruction. Redirect that jump to pass only kModel, leaving other callers alone. The offset and flag come from [the original hook](https://github.com/GELUXRUM/Outfit-ReDress-Fix/blob/5a320207293f25fc1123a3e6a1906d4dff12b826/src/hooks.cpp). The [pinned library](https://github.com/Dear-Modding-FO4/commonlibf4/blob/e69da603a6a8aaad3f4427d785b9a456e95b70c4/include/RE/IDs.h) identifies both functions for 1.10.163.
- **Stray hits:** the limits are the game settings `iFriendHitCombatAllowed` (3) and `iFriendHitNonCombatAllowed` (0). So outside a fight, one hit still makes an enemy.
- **Silent player:** the line gets the path of a voice file that doesn't exist, which the game handles like a mod without voices.
- **Scope zoom:** the game takes as many degrees off the gun's field of view as off the room's. The plugin replaces the function that gives the gun's, so it narrows by the same factor instead. `iZoomedGun` under `[View]` is how much of a scope's zoom the gun takes, in percent. Sights up to 1.5x take all of it, scopes from 4x on take `iZoomedGun`, with a smooth change between.
- **Zoom sensitivity:** the game turns at `fIronSightsFOVRotateMult` times the room's zoomed field of view over `fDefaultFOV` (80): at a room of 110 that is 1.375 times the hip speed with iron sights, and nearly that through a True Through Scope lens, which leaves the room's view alone. At `iZoomSensitivity` 100 the speed is the hip speed over the magnification, at 0 the game's. Our True Through Scope build exports `TTS_LensZoom` for the lens. Mouse and gamepad.
- **Carry weight:** FallUI keeps its number where the game can't reach it, so the plugin writes over the text each time FallUI has drawn it.
- **Field of view:** the room uses `fDefault1stPersonFOV` in first person and `fDefaultWorldFOV` in third, both under `[Display]` in `Fallout4.ini`, so both have to be set there (110 in this list). The game starts the gun with the first of them too, and a save brings its own number. The plugin sets the gun's when the camera is made, when the game resets it on the way to the main menu, and after every load. The console commands `fov` and `setini` change it until the next load.
- **Pip-Boy music:** the Pip-Boy and every radio in the world are receivers of their own, and the game works out the signal for each pair of transmitter and receiver. For the player's receiver, these four transmitters count as switched off, so they get no entry, sound or message. The transmitters themselves stay on. A saved game that was tuned to one of them gets its radio switched off after loading. Quest and distress signals aren't touched, but Taking Independence and other Minutemen quests check whether the player listens to Radio Freedom: set the switch to 0 if those quests are played.
- **Stations on the air:** each station is a quest that has to run. In the base game and its DLCs only Out of Time starts these two, so without the main quest radios in the world would be silent. After every loading screen, and for half a minute after a save has loaded, the plugin starts the ones that have never run, with the console's `startquest`. It leaves a quest alone that runs already or has been stopped. Radio Freedom belongs to the Minutemen quests and Nuka-World Radio starts in Nuka-World, so those stay as they are.
- **Late reload:** the gun is filled by the animation's event `reloadComplete`, and the game can leave the animation before its last step. Where that event lies within 0.01 s of the end, the plugin moves it to 0.3 s before. No list of guns; `EngineFixes.log` names each animation it changed.
- **Early reload end:** HaBCR ends its reload at the event `reloadEnd`, and the player can fire from `initiateStart`. Where `reloadEnd` comes up to 0.1 s after it, the two events change places. Animations with no `reloadEnd` are left alone.
- **Last shell:** the 870's first person reload counts its sixth shell at 5.0 s, during the pump. The count moves to 3.75 s, right after the fifth. That one clip is matched by its length and its `reloadComplete` times; another version of the animation is left alone.
- **Animation sets:** a set is what one kind of actor needs for one kind of gun with its own animations. Each node of a set gets the number set * 512 + n, in 16 bits, so there can be 127. With all taken, the game reads outside its memory and crashes (`BSSubBehaviorGraphSingleton::LoadSubGraph`). Nothing takes that number apart again, it only has to be different from all others. So the plugin counts the nodes of a set when it has loaded, and gives it as many blocks of 128 numbers as it needs, from 507. The blocks are free again when the game deletes the set. If they get scarce, a new set is refused: that actor goes without those animations, and the log says so. The log also says when the 127 are passed.
- **Texture uploads:** the thread that loads a texture waits for an event while another thread hands the data to the driver. The 4096 events take turns, so under heavy loading a newer request can end the wait of an older one, whose data is then overwritten. The plugin makes the thread wait for its own request. `EngineFixes.log` says `woken too early` each time.
- **Rim light:** the number that the console's `cl rim` writes, 0.02.
- **Workshop highlight:** the INI setting `fWorkshopShaderSolidBurstAmount` under `[Workshop]`, set to -2.
- **Lowered gun:** the 3 seconds count while the gun is drawn and nothing is done with it: no aiming, firing, reloading, throwing, melee or sprinting. Combat raises it. The plugin asks the game for the state it uses when a wall is in the way, and skips the game's check that would raise it again while it holds the gun down.
- **Leftover bench:** the game gives movement back and takes the blur away in the destructor of the workbench's menu. If one reference to the menu is never given back, that doesn't run, and the menu's lock on the Pip-Boy gets into every save. The plugin looks 1.5 s after a workbench closed. If its menu is still there, it runs the destructor on the game's main thread, as the game does, and leaves the memory alone, since something may still point there. `EngineFixes.log` says `was never destroyed`, with the references left. Where the lost reference comes from isn't known. After a load, a lock left in the save is lifted. `iLeakBench=1` under `[Debug]` causes the fault on purpose, for the check `tools/game-checks/extra/stuck_bench.py`. 2 also skips the cleanup.
- **Reload log:** `bReloadLog=1` under `[Debug]` in `Data/MCM/Settings/EngineFixes.ini` writes every reload animation's events to the log, while either reload fix is on.

## First person while prone

At GameDataReady, after both DLLs have loaded in either order, Engine Fixes looks up `extern "C" bool Prone_BlocksThirdPerson()` in `Prone.dll`. It must read only a published flag, with no game access. Keep it true from the start of entry through recovery until the normal pose is safe to show. Both DLLs must stay loaded.

Before entering, Prone must check first person and call `extern "C" bool EngineFixes_ProneViewReady()` in `EngineFixes.dll`. Refuse entry if the export is missing or returns false. It reports successful setup of the provider, first-person handler and idle guard. It doesn't detect later hook replacement. Without the provider there's no idle hook. The reload patch and its two-way view lock still depend on `bReloadAndView` alone.

The first-person button handler rejects TogglePOV through release and ZoomOut during the lock. In 1.10.163, the handler at RVA 0x1243EA0 checks for a fresh down for ZoomOut. TogglePOV can set the byte at +0x83 again on a held frame or release. The iron sights button slot just returns. Returning to first person is allowed unless reloading with the fix on.

The idle input sink at RVA 0x1249C90 checks the camera's auto-vanity flag and calls 0x124E6D0, also called from 0x1249723. That function selects camera state 1 (auto vanity). We skip only this entry while locked. There is no forced switch back. Prone is responsible for restoring a safe pose before engine-controlled views such as dialogue, death and VATS. Console commands and other plugins that set the camera directly bypass the input rules.


## Credit

[Outfit ReDress Fix 1.0.0](https://www.nexusmods.com/fallout4/mods/72657) by Snapdragon (diagnosis and fix) and GELUXRUM (plugin). The adapted hook remains under the [MIT license](data/EngineFixes/Outfit-ReDress-Fix-LICENSE.txt), copyright (c) 2023 GELUXRUM. The notice ships with the DLL.

The remaining code is our own. Where to make the changes for the lockpick and the silent player comes from [Remember Lockpick Angle NG](https://github.com/Ungeziefi/Remember-Lockpick-Angle-NG) by Ungeziefi and [Silent Protagonist NG](https://github.com/TheGamerX20/SilentProtagonistNG) by TheGamerX20, both GPL-3.0. The ideas for the others come from the mods in the table; that sets can share the numbers is from [JOURNALISM](https://www.nexusmods.com/fallout4/mods/113281) by Jaymach.
