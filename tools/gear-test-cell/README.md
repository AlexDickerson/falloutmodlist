# Gear test range

Builds a test room that holds the modlist's guns, armor, ammo, aid and loose attachments in labeled lockers. Dev only: keep it out of the Wabbajack list.

## In game

- `coc DebugRange` takes you there. It is Bethesda's own unused firing range, with 27 target dummies at increasing distances and a navmesh, so spawned enemies can move.
- 21 enemies stand in a row about 10 m out: raiders, Gunners in light, medium and heavy armor, power armor, synths, ghouls, a super mutant, robots and creatures up to a behemoth. They take stats, armor and looks from the live enemy records, and they don't start fights. They are restrained as they load and their AI is switched off 2 seconds later. They come back within about 20 seconds of dying.
- Turn around on arrival: the lockers are stacked five high in a wall behind you, with a doorway in the middle. Weapons and ammo are left of it, armor, aid, magazines and materials right of it. Stacks read top to bottom, then left to right.
- Through the doorway is an aisle with the loose attachments, one or more lockers per mod, alphabetical along the near side and back along the far side.
- Gun lockers also hold ammo for those guns. Locker names come from the gun's base ammo; some default parts change it.
- The benches are to the left as you arrive: weapons, armor, chemistry, cooking and a Nuka-Mixer together, then a power armor station with three empty frames and a robot workbench further along that side. Enabled mods add no bench types of their own. The benches only use what you carry: the "Crafting materials" locker holds 1,000 of each material, and ingredients are in the food and drink lockers.
- `player.modav carryweight 5000` helps. To refill a locker, click it in the console and run `resetinventory`.
- Spawn a Gunner with `player.placeatme 0DE969`. `tai` with the actor selected freezes it.
- Use a throwaway save.
- To see what the enemy script does, set `bEnableLogging=1` and `bEnableTrace=1` under `[Papyrus]` and read `Logs\Script\User\GearTest.0.log`.

## Quick start

`IronManQuickStart.esp` is a separate dev-only plugin: a new game goes straight to the range, asks male or female, sets every SPECIAL stat to 5 and hands out SKK Fast Start's gear. Switch it off for the normal start. It does nothing in older saves.

```
python quickstart.py --data "<game Data folder>" --skk "<SKKFastStartNewGame.esp>" --out ready
```

- To start in another room, add `--marker "Killhouse.esp:812"`: a marker in that room, placed as a persistent reference. If that plugin is off, the game starts in the range.
- The prologue starts as usual, because it is what gets the game off the loading screen. As soon as it has set itself up, the script ends it the way SKK Fast Start does, so the bathroom shows for a few seconds. SKK Fast Start's own quest is kept from starting. The script then puts the main quest where the normal start leaves it, outside the vault with `MQ102` at stage 10, because other mods wait for that.
- Don't use Bethesda's debug setting `MQ101Debug` = 2 to skip the prologue: the new game then never leaves the loading screen.
- The game has no script function to change the player's sex, so it runs `sexchange` through Garden of Eden.
- With script logging on, it writes each step to `Logs\Script\User\QuickStart.0.log`.
- It needs SKK Fast Start (a master) and Garden of Eden. Load it after `GearTest.esp`.

## Mods for the equipped gun

The button ahead and to the left of the arrival point gives one of every loose mod that fits the gun in hand, skipping the ones already carried. It is its own plugin, `GearTestMods.esp`, loaded after every gun mod:

```
python modbutton.py --copy "<folder with copies of the mod plugins>" --data "<game Data folder>" --out ready
```

A mod counts when it shares a target keyword with the gun and goes in a slot that the gun, or another mod for it, has. Mods without a loose item can't be given. Like the other plugins, it lists most gear mods as masters, so rebuild it with them.

## Rebuild

Do this after any mod is added, removed or updated. The plugins list most gear mods as masters, so **the game will not start with one of them missing**: switch the four GearTest plugins off before changing mods.

```
python scan.py  --copy "<folder with copied plugins>" --data "<game Data folder>" --out gear.json
python build.py --gear gear.json --data "<game Data folder>" --out ready
python check.py --gear gear.json --data "<game Data folder>" --out ready
```

`--copy` takes a folder with every enabled mod plugin, `plugins.txt` and `manifest.tsv`. On Alex's PC that is `Stream Work\_live-plugins`. `--mo2 "<MO2 folder>"` reads the live files instead, but that can block an install.

To build ahead of an install, add `--pending <plugin file>` to `scan.py` for each plugin that is about to change.

To place containers from another plugin, such as the assembled gun builds, add `--boxes <plugin file>` to `build.py`, once per plugin and always in the same order. Boxes named "Outfits: ...", "Armor sets: ..." or "Geared outfits: ..." go right of the armor, others left of the guns. Copy those plugins into the output folder before running `check.py`, and name any plugin they take new items from with `--needs`. They must load before `GearTest.esp`.

Python 3.10 or later, no packages. The scripts only read the plugin and game folders.

## How it works

- `scan.py` reads the active plugins in load order and keeps the winning version of each item.
- `build.py` writes `GearTestA.esp`, `GearTestB.esp` and so on, which hold the lockers, split so none passes 250 masters. `GearTest.esp` places them in the room. All are light plugins and load last, in that order.
- The enemies are the `TARGETS` list in `build.py`, by editor id. Each is a new NPC that uses the real one as its template, except for factions, AI, packages and scripts. Avoid leveled records there: they pick a new rank on every reset.
- `pex.py` writes `Scripts/IronManRangeTarget.pex`, the script that freezes and revives them, because the Papyrus compiler isn't part of this setup. `IronManRangeTarget.psc` is the readable version. `check.py` proves the writer by rebuilding one of Bethesda's scripts byte for byte.
- `ids.json` gives every box, enemy and bench a permanent ID. Saves remember them by ID, so commit this file after a build and never renumber it. A box that was opened in a save keeps its old contents there; run `resetinventory` on it or use a new game.
- `contents.csv` lists every locker's items. `skipped.csv` lists items left out: records flagged non-playable, and ones named for traps, robots, companions, menus or tests.
- `check.py` re-reads the finished plugins and checks that every reference resolves.
