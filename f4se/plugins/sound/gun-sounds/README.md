# Gun Sounds

Every shot of the player's guns is made from one of six recordings, one for each family of rounds: pistol (submachine guns too), big handgun, intermediate rifle, full-power rifle, .50 and up, and shotgun. The round, the barrel length and the muzzle device shape it, so two guns that agree on those sound the same, whatever mod they come from. Each recording has its own pitch and EQ. The families are matched in loudness, then each doubling of the powder charge adds 0.6 dB, within a family and between them.

| Part | What it does |
| --- | --- |
| Powder charge | More powder is louder and deeper |
| Barrel | 4 dB louder for half the usual length of the round, with more thump. 4 dB quieter for twice the length |
| Flash hider | Nothing |
| Compensator, brake | 1.5 and 3.5 dB louder and sharper |
| Suppressor | Quieter and duller, by about 16 dB or what is set |
| Moving action | Off. A computed bolt opens after 25 ms and closes after 75 ms. A recording can be set instead |
| Crack | Off. Rounds faster than sound crack, computed from the bullet's speed and size. Subsonic loads in `IronMan_SubsonicAmmo` of GunNoise.esp don't |

The powder and suppressor curves come from measured gunshots. The rest are first drafts.

Energy weapons, launchers and guns that aren't in `IronMan_GunParts.txt` keep their sound. So do other people's guns, for now. Echoes stay as they are.

## Additional rounds

The optional file `Data/F4SE/Plugins/IronMan_GunSounds_Rounds.txt` is read once at startup. Use one row per round with fields separated by spaces. Start a comment with `#`.

- For a new round, give its editor ID and the editor ID of a built-in sound preset from `src/Rounds.h`. A third field can adjust the width in millimetres.
- For a gun that can spawn with different receivers, use an `@profile` name in its Gun Parts ammo field. In the rounds file, give that profile name, a base-game ammo form ID in hex, a built-in preset name and the usual barrel length in centimetres. Repeat for each supported round. The fitted barrel length still comes from Gun Parts. Unlisted rounds keep the original sound.

The first valid entry wins. The file cannot replace built-in presets. Check `GunSounds.log` for counts and invalid lines.

## Settings

The Gun Sounds page in MCM has volumes and switches. The recordings are paths in `Data\MCM\Config\GunSounds\settings.ini`. Put changes in `Data\MCM\Settings\GunSounds.ini` instead, under the same names. A recording has to be an uncompressed WAV file, loose or in an archive; set `fGrains` to the powder charge of its round.

## No audio in this mod

The plugin reads the recordings from the installed mods and writes the shaped shots to `Data\Sound\FX\IronManGunSounds` on the player's PC. The files that ship there are silent. At each game start the plugin silences the ones it filled last time, but after the last session they stay until the next start.

**Before a Wabbajack compile, put the silent files back** by copying the mod folder in again, or derived audio ends up in the list. Test copies (`IRONMAN_COPY=1` to `5`) share the mod folder with the player's game, so each fills and clears only its own 40 files at the top. A start of the player's game still silences them all.

## How it works

Checked in a disassembly of 1.10.163:

- For each shot the game calls the function at RVA E6F3C0, only from E7930F, with the gun's `EquippedWeaponData`. It plays the shot and its echo from `attackSoundData` there. The plugin replaces that call and lends the record its own sound for as long as it takes.
- Guns whose own sound is a loop get single shots, with a single-shot echo from the base game.
- `IronManGunSounds.esp` has 400 sound records, each for one file, in a sound category of its own. The game's category for the player's guns plays at 0.23 of the file (13 dB down), which made the shots weak. Ours plays at full volume and follows the effects slider. A slot is filled when a new combination is drawn and not used again until the next start, so it doesn't matter if the game keeps what it has read.
- `src/Shot.h` does the same sums as the sound page. Change both together.

`GunSounds.log` in the F4SE log folder has a line for each shot it makes.

`tools/make_esp.py` writes the ESP and the silent files. Needs Address Library for F4SE Plugins, the GunParts mod folder and Fallout4.esm.
