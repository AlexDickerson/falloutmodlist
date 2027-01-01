# Magazines

During a fight, a reload swaps the magazine in the gun for the fullest spare, and the old one keeps the rounds it had left. Loose ammo stays the only item in the inventory. This is the core of the [magazines and rig design](https://claude.ai/artifact/AN7DWcyqW5mMwHcaDLy8jA); the [rig](../rig) sets the number of magazines.

- Each gun gets the spare magazines that the worn rig has pouches for. Without `Rig.dll`, or with the weapon slots off, it gets 4, or 2 if they hold more than 40 rounds. They are full as long as you carry the ammo.
- Tracking starts with combat or with the first shot, so hidden shots count too.
- Each magazine has its own ammo, chosen on the [rig](../rig) screen. Without a choice it is the gun's standard ammo, or what is loaded if you carry none of that. A magazine whose ammo you don't carry stays empty.
- The reload key loads the fullest magazine with the ammo that is in the gun. If there is none, it takes any other magazine.
- The ammo key of [Ammo Switch](../ammo-switch) (B) chooses the ammo of the next magazine, and the reload key then loads it, also when the gun is full. The old magazine becomes a spare with its rounds and its ammo. During a fight only the types in your magazines can be chosen, and outside one every type you carry. A switch in MCM makes the ammo key reload at once.
- A gun without magazines, such as a tube shotgun, can go to any shell you carry, in a fight too. It is emptied and loaded from the start. No rounds are lost.
- The reload key swaps nothing if no spare of that ammo is fuller than the magazine in the gun. The magazine icons then blink, and a line across them shows how full the gun's own magazine is. The first time after the game starts, a message says it in words. The message repeats whenever the icons are hidden or unavailable.
- With no spares left, the gun reloads from loose ammo, and that takes 3 times as long: it goes down, comes up again after a while and then reloads at normal speed. The trigger brings it up early, without the reload. The factor is in the mod settings menu (MCM) under Magazines, and 1 turns the wait off. Guns without magazines always reload at once.
- A gun put away during a fight has the same rounds in it when you draw it again.
- After 5 seconds without combat and without a shot, everything is topped up. The magazine in the gun is not; reload for that.
- The ammo counter shows the spare magazines as icons in place of the loose rounds, the fullest first. Each is filled as far as it has rounds, and an empty outline is one you used up in this fight. Those with other ammo than what goes in next come last and are fainter. A spare your ammo can't fill isn't shown. With no spares at all, the counter shows 0. `bShowIcons=0` shows their number instead.
- A short reload tap can wait up to two seconds for a draw or shot to finish. The game can check ammo without starting a reload. In that case the normal action is retried every 0.3 seconds until accepted. Firing, sprinting, opening a menu, changing weapons or pressing the key again cancels the pending tap. Only a dropped key that skipped the ammo check can use the animation fallback. A dropped short press that should draw a holstered gun is asked for again the same way. Crank guns such as the laser musket are left out of the reload part. `bFixStuckReload=0` turns both off.
- A crank gun such as the laser musket takes no further press of the reload key once the cranks under way will fill it. The game would otherwise play one crank more, which loads nothing.
- It only applies to the player.

`F4SE/Plugins/Magazines.ini` sets the numbers; `iMagazines=0` switches magazines off, rig or not. It is read each time a save loads.

## Reloading an empty gun by itself

The switch "Reload an empty gun by itself" is in the mod settings menu (MCM) under Magazines, and applies when the pause menu closes. It is off by default: an empty gun waits for the reload key. MCM keeps the change in `MCM/Settings/Magazines.ini`.

The base game reloads by itself, when the last round is fired, when the trigger is pulled on an empty gun and when VATS ends. This plugin stops all three, and pulling the trigger on an empty gun does nothing and makes no sound. It replaces the mod [Manual Reload](https://www.nexusmods.com/fallout4/mods/76076), which stops the first two. NPCs still reload by themselves. With the switch on, this plugin starts the game's own reload a quarter of a second after the gun is empty, if there is ammo for it. That covers guns without magazines and a gun that is drawn empty. It leaves out guns that are cranked, such as the laser musket, and VATS. After three reloads that left the gun empty, it waits for the key.

## Guns without magazines

`F4SE/Plugins/Magazines_LooseGuns.txt` lists the tube shotguns, revolvers, lever actions, internal magazines and single shots. They reload from loose ammo as before, and so do guns that hold one round or load one at a time. The list goes by name and by what the real gun has, so a mod's animation can disagree with it. A fourth field on a line, such as `|10`, keeps the gun loose only while it holds at most that many rounds: the SKS loads stripper clips into its fixed 10-round magazine, and has magazines once a larger one is attached. Guns that load shell by shell through Bullet Counted Reload must be on it, because that mod changes the gun's capacity during a reload.

## Known limits

- Two copies of the same gun share their magazines.
- A larger magazine attached during a fight keeps the spares at their old size until they are topped up.
- A choice for the next reload is forgotten when a save loads.
- Without `AmmoSwitch.dll` 0.2.0 or newer, a gun has only its standard ammo.
- A tube holds one type of shell at a time, never a mix.
- The wait goes by how long the gun's last reload took. For a gun that wasn't reloaded since the game started, it counts on 3 seconds.

## How it works

The game takes a round from the inventory only when it is fired, so the plugin never moves ammo. It keeps a list of how full each spare is, and trims it if ammo is dropped or fired from another gun.

| Hook | Use |
| --- | --- |
| `PlayerCharacter::Update` | Sees combat, shots and the gun in hand, and runs the timer |
| `PlayerCharacter::ReloadWeapon` | Fills the gun. The game's own `equippingAmmoCount`, meant for quick keys, caps the rounds |
| `ReadyWeaponHandler::OnButtonEvent` | The reload key. Without a spare, the reload it asks for is refused and the gun is put away the way the game does it. The key does nothing until the gun is up |
| `ReloadCompleteHandler` | Tells a finished reload from drawing a gun, which also fills it |
| The condition for reloading | Refuses a reload to an emptier magazine. Ammo Switch hooks the same call and both run |
| The function that feeds the ammo counter | Shows the number of spare magazines as the reserve |
| `PlayerControls::DoAction` | Called to start the reload of an empty gun, as Ammo Switch does. Two of the game's own calls to it and one branch in the code for a fired shot are changed, so that the game doesn't start one |
| `HUDMenu::AdvanceMovie` | Draws the icons into the counter's clip and hides the number. Needs no change to `HUDMenu.swf`; if the clip isn't found, the number stays |

A change of ammo goes through Ammo Switch: the condition for reloading refuses the game's own reload, and the next player update has Ammo Switch change the ammo and start one. `include/NextMagazineAPI.h` lets another plugin, such as a radial menu, list the types and choose one. `Magazines_NextRounds` says how many rounds the next reload puts in the gun, or the one under way.

Magazines are stored in the F4SE save file only while a fight is tracked. Loading a save or starting a new game clears pending key presses, retries and refusal cues. Completed timing samples stay for the session. Removing the plugin loses nothing.

Needs Address Library for F4SE Plugins. `Magazines.log` in the F4SE log folder has a line for each press of the reload key, for each dropped press that was made up for, for each gun taken in hand, for each start and end of tracking, and for each reload or draw in between, with the rounds in every spare.

For a short press with no reload visible at release, the log records the magazine decision, ammo check and spare counts when available. Check the next lines for retries or a delayed start. The game does not report every internal reason for declining an action. A key that never reaches the handler leaves no release line.
