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

`IronManQuickStart.esp` is a separate dev-only plugin: a new game goes straight to the range, asks male or female, sets every SPECIAL stat to 10 and carry weight to 100,000, and hands out SKK Fast Start's gear and 1000 of every ammo in use. Switch it off for the normal start. It does nothing in older saves.

```
python quickstart.py --data "<game Data folder>" --skk "<SKKFastStartNewGame.esp>" --gear gear.json --out ready
```

- To start in another room, add `--marker "Killhouse.esp:812"`: a marker in that room, placed as a persistent reference. If that plugin is off, the game starts in the range.
- The prologue starts as usual, because it is what gets the game off the loading screen. As soon as it has set itself up, the script ends it the way SKK Fast Start does, so the bathroom shows for a few seconds. SKK Fast Start's own quest is kept from starting. The script then puts the main quest where the normal start leaves it, outside the vault with `MQ102` at stage 10, because other mods wait for that.
- Don't use Bethesda's debug setting `MQ101Debug` = 2 to skip the prologue: the new game then never leaves the loading screen.
- The game has no script function to change the player's sex, so it runs `sexchange` through Console Bridge (0.6.9 or newer).
- With script logging on, it writes each step to `Logs\Script\User\QuickStart.0.log`.
- It needs SKK Fast Start (a master) and Console Bridge. Load it after `GearTest.esp`.

## Mods for the equipped gun

The button ahead and to the left of the arrival point gives one of every loose mod that fits the gun in hand, skipping the ones already carried. It is its own plugin, `GearTestMods.esp`, loaded after every gun mod:

```
python modbutton.py --copy "<folder with copies of the mod plugins>" --data "<game Data folder>" --out ready
```

A mod counts when it shares a target keyword with the gun and goes in a slot that the gun, or another mod for it, has. Mods without a loose item can't be given. Like the other plugins, it lists most gear mods as masters, so rebuild it with them.

## Test kit for a round

The button to the right of the killhouse button gives everything the current test round needs. It only tops up: a second press adds what is missing up to each count, so it also refills ammo. The first press raises carry weight by 5,000 in that save. Items that aren't in the game are counted on screen and named in `Logs\Script\User\TestKit.0.log` when script logging is on.

Its plugin, `IronManTestKit.esp`, needs only the base game and stays the same. Each round gets its own `Scripts\IronManTestKit.pex`, which the game reads when it starts.

A check, or a whole section, in a round's JSON names what it needs:

```
"kit": [
  {"plugin": "mwm19.esp", "id": "000800", "label": "M19"},
  {"plugin": "Munitions - An Ammo Expansion.esl", "id": "000FAF", "count": 200, "label": "9mm rounds"}
]
```

- `id` is the ID inside that plugin. A full ID copied from the game works too.
- `count` is 1 when left out. When two checks name the same item, the larger count counts.
- Name single items only: a leveled list would give more on every press. Power armor frames can't be carried, so they can't be in a kit.
- A gun comes as the game would spawn it. To test an attachment, list its loose mod.

```
python testkit.py --find "P320" --known contents.csv                      find an item's plugin and ID
python testkit.py --round next-round.json --known contents.csv --check    check the entries
python testkit.py --round 2026-12-25-0105.json --known contents.csv --out ready    write the round's script
python testkit.py --button IronManKillhouse.esp --out ready               write the plugin, only if the button changes
```

`contents.csv` is the item list that `build.py` writes. An item missing from it may still exist, because the list is only as new as the last build.

On a PC without `contents.csv`, leave out `--known`. The script needs Python 3 and, from this folder, `testkit.py`, `build.py`, `pex.py`, `esp.py` and `IronManTestKit.psc`.

Before placing something new in the room, `near.py` lists what already stands near a spot.

## After every install that adds gear

```
python coverage.py --data "<game Data folder>" --copy "<live-plugin snapshot>"
```

It exits 1 and lists every gun, armor piece and ammo that is in no box, and writes them to `newgear.json`, which `testkit.py` adds to each round's kit until the next run that finds something missing. Then rebuild (scan, build, check, modbutton, quickstart) and confirm with `--cell ready`. The one-piece outfits of IronManOutfits.esp must be in a box too; if one is not, rebuild them with [tools/outfits](../outfits).

A plugin that must not be a master of the main boxes goes in `own-boxes.txt` beside the scripts (one file name per line, not committed). `scan.py` leaves it out, and `coverage.py` still requires its items to be in some `GearTest*.esp` box.

`ownbox.py` builds that box plugin: one box holding the plugin's guns, armor and ammo (see its header for the command). Run `coverage.py` before it, so the new items also reach the test kit. Such a box plugin goes only where its plugin goes.

## Editable suits

Two boxes to the right of the test kit button, "Suits: modular" (the items of [tools/suits](../suits)) and "Suits: loose parts" (two of each medium and heavy part). They are their own plugin, `GearTestSuits.esp`, which needs `IronManSuits.esp` and `IronManSuits2.esp`, so it goes only where they do. Load it after both and `GearTest.esp`. The other range plugins don't depend on it.

```
python suitbox.py --room IronManKillhouse.esp --box GearTestOutfits.esp --suits IronManSuits.esp --out ready
```

It reads the item IDs from `tools/suits/ids.json`, so keep the two folders side by side. BoS Recon and the IEX suit have no heavier parts.

## Long range and vendor

A button near the arrival point leads to a 250 m hall (also `coc IronManLongRange`), and a button there leads back.

- **Targets** at 10, 25, 50, 100, 150, 200, 220 and 240 m, one lane each. They wear nothing, and after a hit a message gives the distance and the health lost. They heal right away. Bullets are removed at about 229 m, so the 240 m one should never be hit.
- **Markers:** a crate on the right wall every 25 m, two stacked every 100 m.
- **Vendor:** the button next to them opens trading. They carry ammo, a little medicine, a few guns and armor, and only 1,000 caps. The button tops you up to have caps to spend.

A **Go to Sanctuary** button near the arrival point fast travels to the Sanctuary map marker.

`python longrange.py --killhouse "<IronManKillhouse.esp>" --out ready` writes `GearTestRange.esp` and three scripts. It needs only `Fallout4.esm` in game, loads before `GearTest.esp`, and goes in the "Gear Test (dev only)" mod, whose `IronManRangeTarget.pex` the targets also use.

## Notes box

`python notebox.py --data "<folder with Fallout4.esm>" --room IronManKillhouse.esp --box GearTestOutfits.esp --out ready` writes `GearTestNotes.esp`: one box under the suit boxes with voice holotapes from the base game (so static means a fault) and some paper notes. It prints what it took. It needs only `Fallout4.esm`.

## Picture room

`coc IronManPictureRoom` is an empty room for taking pictures: nobody in it, plain walls and floor, the same light at any hour. It is about 14 m square, and you arrive at one side looking at the middle. `python studio.py --killhouse "<IronManKillhouse.esp>" --out ready` writes `GearTestStudio.esp`. It needs only `Fallout4.esm`.

## Rebuild

Do this after any mod is added, removed or updated. The plugins list most gear mods as masters, so **the game will not start with one of them missing**: switch the four GearTest plugins off before changing mods.

```
python scan.py  --copy "<folder with copied plugins>" --data "<game Data folder>" --out gear.json
python build.py --gear gear.json --data "<game Data folder>" --out ready
python check.py --gear gear.json --data "<game Data folder>" --out ready
```

`--copy` takes a folder with every enabled mod plugin, `plugins.txt` and `manifest.tsv`. On Alex's PC that is `Stream Work\_live-plugins`. `--mo2 "<MO2 folder>"` reads the live files instead, but that can block an install.

To build ahead of an install, add `--pending <plugin file>` to `scan.py` for each plugin that is about to change.

The gun containers leave out guns whose editor ID says unique. The assembled gun builds are no longer placed.

To place containers from another plugin, such as the outfits, add `--boxes <plugin file>` to `build.py`, once per plugin and always in the same order. Boxes named "Outfits: ...", "Armor sets: ..." or "Geared outfits: ..." go right of the armor, others left of the guns. Copy those plugins into the output folder before running `check.py`, and name any plugin they take new items from with `--needs`. They must load before `GearTest.esp`.

Python 3.10 or later, no packages. The scripts only read the plugin and game folders.

## How it works

- `scan.py` reads the active plugins in load order and keeps the winning version of each item.
- `build.py` writes `GearTestA.esp`, `GearTestB.esp` and so on, which hold the lockers, split so none passes 250 masters. `GearTest.esp` places them in the room. All are light plugins and load last, in that order.
- The enemies are the `TARGETS` list in `build.py`, by editor id. Each is a new NPC that uses the real one as its template, except for factions, AI, packages and scripts. Avoid leveled records there: they pick a new rank on every reset. The Brotherhood Knight takes its suit from a copy of the base game's record, because `IronManPowerArmor.esp` puts those soldiers on foot.
- `pex.py` writes `Scripts/IronManRangeTarget.pex`, the script that freezes and revives them, because the Papyrus compiler isn't part of this setup. `IronManRangeTarget.psc` is the readable version. `check.py` proves the writer by rebuilding one of Bethesda's scripts byte for byte.
- `ids.json` gives every box, enemy and bench a permanent ID. Saves remember them by ID, so commit this file after a build and never renumber it. A box that was opened in a save keeps its old contents there; run `resetinventory` on it or use a new game.
- `contents.csv` lists every locker's items. `skipped.csv` lists items left out: records flagged non-playable, and ones named for traps, robots, companions, menus or tests.
- `check.py` re-reads the finished plugins and checks that every reference resolves.

## Review locker

Use a private JSON array of test kit sections with only the review items. Give each entry a plugin name and local form ID. Supply the planned load order as one plugin per line, starting with Fallout4.esm. Include the review plugins in own-boxes.txt so the main lockers stay independent.

```
python reviewbox.py --room GearTest.esp --box GearTestOutfits.esp --kit review.json --order order.txt --out ready
```

Load GearTestGunReview.esp after the named plugins and GearTest.esp. In DebugRange face the targets and walk right past the switches. The box is labelled **Gun review**. Keep it and the test kit out of release.
