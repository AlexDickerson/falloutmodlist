# F4SE plugins

Our own script extender plugins, for Fallout 4 1.10.163 with F4SE 0.6.23. Each folder in `plugins/` builds one DLL. A new feature goes into the DLL it fits best, see [Add a feature](#add-a-feature).

| Plugin | Purpose | In the released list |
| --- | --- | --- |
| [ui](plugins/ui) | The HUD, inventory, item cards, previews and prompts: the features below | Not yet, waits for a game test |
| [gunplay](plugins/gunplay) | Ammo, magazines, reloads, fire modes, handling, damage and noise of guns: the features below | Not yet, waits for a game test |
| [gameplay](plugins/gameplay) | What SPECIAL, power armor and crafting do: the features below | Not yet, waits for a game test |
| [visuals](plugins/visuals) | Muzzle flashes, gun lights, night vision and world colors: the features below | Not yet, waits for a game test |
| [sound](plugins/sound) | Gunshots and distant gunfire: the features below | Not yet, waits for a game test |
| [shootable-lights](plugins/shootable-lights) | Player bullets dim matched interior ceiling lights | No, experimental |
| [console-bridge](plugins/console-bridge) | Run console commands from files and read the output | No, development only |
| [ai-tests](plugins/ai-tests) | Plays scripted enemy AI tests by itself and records them | No, development only |
| [enemy-awareness](plugins/enemy-awareness) | Each enemy knows only what it saw, heard or was told about where you are, and has to shout to tell the others | Not yet, waits for a game test |
| [engine-fixes](plugins/engine-fixes) | Small changes that fit in no other plugin, such as no fog in interiors and a silent player. Each has its own switch | Not yet, its automatic checks have passed in a test copy |
| [memories](plugins/memories) | Plays a prepared save as a memory and comes back to the player's own game, with a reward | Works in a game copy with the Castle fight as the first memory, not in the live list |
| [suit-parts](plugins/suit-parts) | One suit item whose limbs, paints and extras are attachments, without a record for each mix | Trial, test profile only |
| [prone](plugins/prone) | First-person prone stance with a shorter movement shape and lowered hit bodies | No, requires Engine Fixes view protection and in-game review |
| [site-markers](plugins/site-markers) | Marks places and objects in the game, with notes, and writes them to a file for editing | No, development only |
| [area-cells](plugins/area-cells) | Test: loads every cell of the player's area and no others, in any shape | No, test only |
| [object-swapper](plugins/object-swapper) | Swaps placed objects for others, as `_SWAP.ini` files say. Made from Base Object Swapper by powerofthree | Not yet, works in a test copy |
| [error-report](plugins/error-report) | One key saves a bug report with a note, screenshot and logs | Not yet, waits for a game test |

Five of them hold several features each. A feature has its own folder, README, log (`<Feature>.log`), MCM page and settings, and a switch in `Data\F4SE\Plugins\<DLL>.ini`. If one can't start, the others still do. What they save lies in the DLL's part of the save, under the feature's own mark.

| Feature | In | Purpose |
| --- | --- | --- |
| [blocked-shot-icon](plugins/ui/blocked-shot-icon) | IronManUI | A shield next to the enemy health bar shows when armor stopped your shot. Works through damage-threshold |
| [field-inventory](plugins/ui/field-inventory) | IronManUI | Test panel for a new inventory screen, drawn by PrismaUI |
| [hud](plugins/ui/hud) | IronManUI | Our own look for the HUD, drawn inside the game's HUD menu. So far the ammo counter, health, radiation and action points |
| [interactions](plugins/ui/interactions) | IronManUI | Prompts to equip, eat, take, trade and fill bottles, and glass that breaks and distracts when it is shot |
| [item-card-info](plugins/ui/item-card-info) | IronManUI | The item card shows which weapons need power armor, what an ammo type does and who made the item, and armor reads as damage threshold |
| [magazine-windows](plugins/ui/magazine-windows) | IronManUI | A magazine with a window empties as its gun is fired. Goes with the models that tools/magazine-windows prepares. So far the M4A1's standard magazine |
| [worn-preview](plugins/ui/worn-preview) | IronManUI | Test: armor shown on a copy of the player's body in the container preview |
| [ammo-modifiers](plugins/gunplay/ammo-modifiers) | IronManGunplay | Ammo types change how much armor counts, such as armor piercing. Works through damage-threshold |
| [ammo-switch](plugins/gunplay/ammo-switch) | IronManGunplay | One key switches the gun in hand to another ammo type |
| [bullet-speed](plugins/gunplay/bullet-speed) | IronManGunplay | A bullet flies at the speed of the loaded round, whatever projectile an attachment gives it, and loses damage over the distance it really flew. Goes with the ballistics ESP |
| [bullet-time](plugins/gunplay/bullet-time) | IronManGunplay | Hold a key while aiming to slow time, by an amount that depends on the type of gun |
| [critical-hits](plugins/gunplay/critical-hits) | IronManGunplay | Any hit can be critical, by a chance from Luck, the weapon, perks and items. The effect depends on the type of gun, such as stagger or suppression |
| [damage-threshold](plugins/gunplay/damage-threshold) | IronManGunplay | Armor subtracts from the damage of a hit, on the body part that was hit. The rule is off by default; for now it only logs hits |
| [gun-inertia](plugins/gunplay/gun-inertia) | IronManGunplay | The gun in hand lags behind the player's movements and settles, in first person, with sliders in MCM |
| [gun-noise](plugins/gunplay/gun-noise) | IronManGunplay | How far enemies hear a shot depends on the suppressor and the loaded round |
| [magazines](plugins/gunplay/magazines) | IronManGunplay | During a fight, reloads swap magazines that keep their remaining rounds. Loose ammo stays the only item |
| [reload-rounds](plugins/gunplay/reload-rounds) | IronManGunplay | The Model 1895's partial reload shows as many rounds going in as are missing |
| [rig](plugins/gunplay/rig) | IronManGunplay | A worn chest rig decides how many magazines, Stimpaks and consumables the player can reach in a fight, with a screen for its pouches |
| [select-fire](plugins/gunplay/select-fire) | IronManGunplay | One key switches the gun in hand between semi-auto, 3-round burst and full auto; a selector on the ammo counter shows which |
| [shell-reload](plugins/gunplay/shell-reload) | IronManGunplay | Guns that load single rounds load only as many as are missing. Based on HaBCR and replaces it; never both |
| [slide-lock](plugins/gunplay/slide-lock) | IronManGunplay | The slide or bolt of an empty gun stays back until it is reloaded, in first person |
| [weapon-strength](plugins/gunplay/weapon-strength) | IronManGunplay | Guns need Strength. Too little adds recoil, spread and sway, and spare Strength takes some away |
| [derived-stats](plugins/gameplay/derived-stats) | IronManGameplay | Endurance sets how many action points the player has, Agility how fast they come back. Also ties the compass, reload speed and the weight of armor to SPECIAL |
| [free-crafting](plugins/gameplay/free-crafting) | IronManGameplay | Crafting needs no perks and no materials; guns and armor stay uncraftable |
| [power-armor-weapons](plugins/gameplay/power-armor-weapons) | IronManGameplay | Heavy weapons need power armor, and guns made for human hands can't be used in it, for the player, companions and human NPCs |
| [gun-lights](plugins/visuals/gun-lights) | IronManVisuals | One key for the flashlight on the gun in hand, one for its laser |
| [muzzle-flash](plugins/visuals/muzzle-flash) | IronManVisuals | The muzzle flash and its light depend on the muzzle device and the barrel length |
| [night-vision-light](plugins/visuals/night-vision-light) | IronManVisuals | A soft camera light while night vision is active |
| [world-colors](plugins/visuals/world-colors) | IronManVisuals | Tones down loud colors of listed textures while they load, such as shipping containers |
| [distant-gunfire](plugins/sound/distant-gunfire) | IronManSound | Rapid gunfire far away keeps its full volume when sound takes time to travel. Goes with the gunfire echo ESP |
| [gun-sounds](plugins/sound/gun-sounds) | IronManSound | Shapes the player's gunshots by round, barrel length and muzzle device |

## Build

GitHub Actions builds every push to `main` and every pull request that changes code in this folder; edits to `.md` files alone are skipped. A newer push cancels the build it replaces. Download the `f4se-plugins` artifact from the run within 7 days: it holds one MO2-style folder per plugin.

The planner in `ci/reuse.py` checks each plugin's code, tests, build file, sibling include directories and the shared headers it includes, including indirect ones. Changing the library, toolchain or common build recipe invalidates every DLL. Packaging changes alone leave the DLLs reusable. The "Collect" step lists which ones were compiled, and a DLL's log names the commit it was compiled from, which can be older than the run.

Files in `data/` always come from the current checkout. If a test reads a shipped file, add that path under its DLL's folder in `TEST_DATA` so changing the file runs the test. Shared tests have their own input hash and can run even when every DLL is reused. Run the planner tests from `f4se/` with `python -m unittest discover -s ci` (Python 3.11 or newer).

Incremental builds compile on one runner. Full builds split the plugins across four Windows runners, run the shared tests once and combine the results. Download `f4se-plugins` as usual. The one-day `plugin-part-*` artifacts are temporary. If they have expired, rerun the whole build. Manual runs always build from scratch. Untick `parallel` to compare a single runner on the same commit or if runner capacity is limited.

The separate F4SE library cache workflow runs on main and survives newer pushes. A cache miss only adds the work needed to compile the library when a plugin needs building. Keep compiler settings in `ci/compile/action.yml` and `xmake.lua` so they participate in the cache keys.

To build on a PC, install Visual Studio 2022 with C++ and [xmake](https://xmake.io), then run this from `f4se/`:

```
git submodule update --init --recursive
python ci/fix_library.py
xmake config -m releasedbg
xmake build
xmake test
```

Set `BUILD_PLUGINS` to a comma-separated list of folders in `plugins/`, such as `ui,gunplay`, to build only those.

Leave `XSE_FO4_MODS_PATH` and `XSE_FO4_GAME_PATH` unset. CommonLibF4 uses them to copy builds straight into a mod or game folder.

## Releases

Start the workflow by hand on `main` with `release` ticked:

```
gh workflow run f4se-plugins.yml -f release=true
```

It compiles everything from scratch, then publishes a GitHub pre-release tagged `plugins-<date>` with one zip per plugin, a source zip and `SHA256SUMS.txt`. A plugin is left out when the table above says "No, ..." or "Trial, ..." for it. The zips and DLLs are signed with [build attestations](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations), which show that GitHub built a file from this repository: `gh attestation verify <file> --repo AlexDickerson/falloutmodlist`. This is not a Windows code signature.

The zips take their version numbers from each plugin's `set_version`, so raise it when a plugin changes.

## Add a feature

Create `plugins/<DLL>/<feature>/` with `README.md`, `src/`, its game files in `data/<Feature>/` and, for tests, `xmake.lua`, using `gunplay/slide-lock` as the example. Add it to the list in the DLL's `main.cpp` and to its ini.

- Start in `void Features::<Feature>(Feature& a_feature)`. Get messages with `a_feature.Listen` and keep data in the save with `a_feature.Keep`. Never register a listener or save callbacks with F4SE: it has one of each per DLL.
- The list in `main.cpp` is in alphabetical order, as F4SE loads DLLs. Several features hook the same places, and the last one is called first.
- Raise the DLL's trampoline size in `main.cpp` by what the feature's hooks need.
- Names outside an unnamed namespace must differ from those of the DLL's other features, or the linker silently keeps one of the two. `ci/test_groups.py` checks this.
- To call another feature, also in the same DLL, give it an API header like `gunplay/rig/include/RigAPI.h`. `FeatureLink::Find` returns null when the other one is off.
- The traps below count here too.

## Add a plugin

Create `plugins/<name>/xmake.lua` and `plugins/<name>/src/`, using console-bridge as the example. The build finds it by itself. Put an ESP or other game files in `plugins/<name>/data/<DLL name>/`. Code that several plugins use goes in `shared/`.

- Add the `ironman.plugin` rule and call `Startup::Init` from `shared/Startup.h` instead of `F4SE::Init`. It keeps the logs of the last five game starts (`Name.1.log` is the newest of them) and logs the commit the DLL was built from.
- Put only library headers in `pch.h`. Every edit to it costs a full build.
- Export `F4SEPlugin_Query` as well as `F4SEPlugin_Load`. F4SE 0.6.23 ignores a DLL without both, and the CommonLibF4 template only has the second.
- Refuse any runtime other than 1.10.163.
- On 1.10.163 neither the player's update nor F4SE's tasks run on the thread of the game's main loop: both run on worker threads, and not on the same one. The game keeps the two apart: none of 18,561 short tasks overlapped with the player's update, where about 275 would have if nothing did (Console Bridge's `!threads`, standing, walking and in a fight). Not measured: other actors' updates, long tasks, and whether two tasks can overlap. `GameThread::AddTask` from `shared/GameThread.h` logs where each piece of work runs, in lines starting with `thread check:`. "Elsewhere" there is normal and no fault.
- Store the game's own function before you hook it. `original = table.write_vfunc(...)` and `original = ...write_call<5>(...)` store it afterwards. `kGameDataReady` arrives on a loading thread while the main loop already runs, so a call in between goes to address 0 and the game crashes (Site Markers 0.1.3 did, twice). Hooks set in `F4SEPlugin_Load` or at `kPostLoad` are safe either way, because the main loop doesn't run yet. The safe order, where `original` is a `REL::Relocation`:
  ```cpp
  REL::Relocation<std::uintptr_t> table{ vtable };
  Hooked::original = reinterpret_cast<const std::uintptr_t*>(table.address())[slot];
  table.write_vfunc(slot, Hooked::Hook);
  ```
- In CommonLibF4's `IDs.h`, the first number of each `VariantID` is the 1.10.163 one.
- Check a new address against the [F4SE 0.6.23 source](https://github.com/ianpatt/f4se/tree/ea143b5) or a disassembly before calling it. A wrong one crashes the game.
- Check a class member the same way before using it, especially one behind a `std::function`. The game's takes 0x20 bytes, today's compiler makes it 0x40, so CommonLibF4 puts everything after it too far on. `ActorValueInfo` is wrong from `formEditorID` onward.

## Library and license

[CommonLibF4, Dear Modding fork](https://github.com/Dear-Modding-FO4/commonlibf4), pinned as a submodule. It is maintained and still carries 1.10.163 addresses; the main libxse version has dropped them. It is GPL-3.0 with a modding exception, so plugins here use the same license, and any DLL we release must come with its source. See [LICENSE](LICENSE) and [EXCEPTIONS](EXCEPTIONS).
