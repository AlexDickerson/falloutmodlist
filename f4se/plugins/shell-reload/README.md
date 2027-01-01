# Shell Reload

Guns that load single rounds, such as pump shotguns, load only as many as are missing. The reload key or the trigger ends the reload after the round at hand. For the player only.

It replaces HaBCR and can't run next to it or Bullet Counted Reload: if either DLL is loaded, this one does nothing and says so in `ShellReload.log`.

## Where it comes from

Based on [HaBCR](https://github.com/EnclaveShrew/HaBCR) by MasterShrew (EnclaveShrew on GitHub), commit `35fc3913d043f07b4f9f6695aaa4f0118232e85f` of 2026-06-15. The hooks, the offsets and the rules are from there. That repository has no LICENSE file. It declares the MIT license in `vcpkg.json` (`"license": "MIT"`) and in `cmake/version.rc.in` (`"LegalCopyright", "MIT License"`). The notice is in [THIRD-PARTY-NOTICES.md](../../THIRD-PARTY-NOTICES.md).

That source is older than the released HaBCR 1.15. What later versions fixed was written anew here from their changelogs, without looking at the released DLL.

## How it finds a gun

By the annotations in the animation that plays, with no list of guns:

| Annotation | Meaning |
| --- | --- |
| `HaBCR_LoopStart`, `HaBCR_LoopEnd` | The part that repeats. Each `reloadComplete` in it is one round |
| `HaBCR_CancelPoint` | The reload can end here as well as at the end of the loop |
| `HaBCR_OutroStart` | Where the closing part starts after a stop |
| `HaBCR_IntroEssential` | The rounds ahead of the loop always go in |
| `event00` | Marker of the older Bullet Counted Reload, for animations without a loop |

The game fills a gun up to its magazine size at each `reloadComplete`. So the size is lowered during the reload, goes up by one at each round, and is put back at the end.

## Different from HaBCR

- The magazine size is put back on the gun it was taken from, never on the one in hand by then, and only if it was changed. A size that something else sets meanwhile stays.
- The clip is looked up among those that play before each use. The game frees it when it stops playing.
- A reload also counts as over when the player has been out of the reload state for 0.2 s. HaBCR waits for certain events, and without one of them later reloads play in full.
- A stopped reload whose closing part puts in rounds gets only those, not a full gun.
- Left out: the functions for other plugins, the actor value `HaBCR_Enabled` and the settings file. Nothing in this repository uses them, and a search of the mod list's DLLs, scripts and plugins by name found no user.

## State

Compared with HaBCR 1.15 in the game on eleven guns (ALE-429): the same rounds go in, and the closing part of an empty reload takes as long. The motion of the Remington 870, Auto-5 and West-Tek APW was looked at in first person.

Keep Engine Fixes' `bReloadEnd` on. Without it the Auto-5 can get stuck after a shot at the very end of a reload, with this plugin as with HaBCR.

`tests/` covers the counting, the jumps and the magazine size without the game.

## A round in the chamber

With Magazines 0.9.0 or newer, the shared Reload setting bChamber lets a player top up a loaded tube. Magazines handles the request at tube size. Shell Reload alone sets the limit at each insertion. It checks the loose-gun classification and uses only equipped instances for the extra round. Missing API, missing list, disabled setting or unmatched gun and size keep the old limit. Ammo Switch empties the gun first, so a change of shells follows the empty rule.

[ShellReload_Tubes.txt](data/ShellReload/F4SE/Plugins/ShellReload_Tubes.txt) uses one line per weapon. Use the plugin, local hexadecimal form ID, empty rule and allowed decimal capacities separated by vertical bars. For a tube of seven with enough ammunition:

| Rule | From empty | With a chambered shell |
| --- | --- | --- |
| rack | 7 before the top-up | 8 |
| port | 8 | 8 |
| clip | 8 with one insertion before the marked loop and none after it, otherwise 7 | 8 |
| inclusive | The listed size already counts the chamber. A listed 8 stays 8 | 8 |

The 590 has both empty sequences. The 1866 has an essential first tube insertion before the loop and cycles at the end. Its first insertion does not establish a port load. The SPAS uses a fixed sequence with enough insertions for a partial reload from one. The Benelli already includes its first shell. No change to the Model 1895 handled by Reload Rounds. Keep Engine Fixes bReloadEnd enabled.

**UNVERIFIED in game.** Check both 590 reloads and the capacity interpretation, every listed tube size, the final pump or lever stroke, and exits from a fixed sequence. Compare the loaded counter and inventory after every completion from empty, one left, tube size, full and short supply. Interrupt after each insertion, swap guns, save and load, die, and repeat with the option off. The original capacity must return even when the gun holds one more. Check the extra round survives drawing and saving. No new engine hook or layout.
