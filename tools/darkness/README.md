# IronManDarkness

Build a test ESP against the full winning load order. The script writes only to a disposable xEdit workspace. See [the audit and limits](FINDINGS.md) before interpreting results.

## Build for review

1. Follow the project's heavy slot procedure first. This wrapper takes no slot. Use a fresh disposable FO4Edit installation with an Edit Scripts directory, isolated Data with every enabled input including official masters, and the matching ordered plugins.txt. Exclude previous output and all comparison mods. A partial load can silently lose winners.
2. From this directory run `python -B -m unittest -v` for offline contract checks. These cover table syntax, byte rounding, inheritance masks and selected script paths. They cannot run Pascal.
3. With PowerShell run `.\build.ps1`. Answer the five prompts with absolute paths. XEdit is the disposable FO4Edit executable, Data the isolated Data directory, Plugins the plugins.txt file, Tools the shared directory containing Run-xEdit.ps1 and ClaudeMasters.pas, Work a **new** output directory. The [wrapper](build.ps1) stages the script and table, passes explicit report, log, backup and temp paths to the runner, and uses direct links without building reverse references.
4. Require exit zero, no FAIL, report ending in RESULT: OK then DONE, and a fresh IronManDarkness.esp in Work. Keep generated files, reports and captures private. Discard failed runs. Rebuild from fresh inputs for each change.
5. Reopen the ESP last in that isolated order, after PRP. Run Check for Errors. Compare against preceding winners, including PRP cells with visibility data. Compare decoded fields with FormIDs resolved, allowing master index changes. Reject missing or extra records, stray dependencies, child groups with placed references, changes to cell flags outside the sky switch, inheritance, geometry, visibility, water, regions or lamp records, and any unexplained field change. Check new IDs are unique and within 800–FFF, helpers resolve, originals remain intact and night links alone change in weather image slots. Verify projected counts in the audit.

## Tuning

Edit [strength.ini](strength.ini) in place. Keep the four rows in order, no spaces. The first three use integer percentages 1–100. Each is a fraction **retained**. 100 disables that component. Use the original list as the all-off control.

* **night** scales Night RGB in weather illumination, six directional ambient colors, sky, fog and cloud colors. Stars, unknown, water multiplier, glare, alpha and other time slots stay intact.
* **interior** scales ambient including six axes, directional light and fog RGB day and night. A linked template with inherited color bits gets a private scaled copy. The cell changes only the complementary local groups. Template copies scale all three groups so cells with different masks can share one copy. Distances, specular, fade and placed lights stay fixed.
* **adaptation** scales HDR Middle Gray on private image spaces for the Night slot and eligible interior XCIM links. This tests a lower exposure target. It leaves speed and limits alone. It can change apparent lamp brightness without changing the lamp's light output. It cannot guarantee a particular exposure response.

* **localSky** at 1 clears Use Sky Lighting on sky-lit interiors when interior is below 100. Show Sky stays intact. Use 0 for the original sky behavior. Compare both before accepting either.

Starting percentages are experimental input scales, not predicted screenshot ratios. Compare physical edits with adaptation at 100 first. Then enable the exposure adjustment in isolation and in combination. Adjust physical inputs first if detection stays too easy. If physical response is good but the settled view rebounds, decrease adaptation in small steps and check highlights. If lamps wash out or shadows crush, back off. Recheck both environments after changing the shared control.

## Results of the first builds (2026-12-31)

[strength.ini](strength.ini) holds the values that passed: night 30, interior 45, adaptation 100, localSky 0. Mean brightness, ours against today: Sanctuary clear 1 AM 7.6 (19.7), Boston Common 4.3 (14.9), Sanctuary cloudy 6.6 (21.3), Sanctuary noon 110.9 (111.0).

* Hubris Comics and Super Duper Mart do not change at noon (59.6 and 21.2). Neither interior, localSky 1 (brighter) nor adaptation 60 reached the proposed targets.
* Adaptation 60 darkened the lamp-lit Andrew Station from 70.7 to 54.1, so keep it at 100.
* xEdit saves the new plugin into Data on exit as well. Delete that copy before the next run.
* A merged or removed master makes the game skip the plugin silently. Rebuild after every change to the plugin list. The masters include test plugins of the played list, so a list without them needs its own build.

## PC acceptance

Use identical saves, camera, FOV, settings and HUD-free crop, weather locked and settled, goggles, flashlight and auxiliary light off. Compare mean 8-bit brightness with the same measurement as the comparison sheets. Capture immediately and again after exposure settles. Check transition from bright to dark and back.

| Scene | Baseline | Target |
| --- | ---: | ---: |
| Sanctuary clear, 1 AM | 19.7 | 7.5 |
| Boston Common clear, 1 AM | 14.9 | 4.6 |
| Sanctuary cloudy, 1 AM | 21.3 | 6.2 |
| Same outdoor scenes at noon | current | unchanged |
| Hubris Comics | 59.7 | ~35.8 proposed |
| Super Duper Mart | 21.9 | ~13.1 proposed |

Sheet C is the chosen exterior reference. The indoor 60% proposal needs approval. Check unlit corners and lamp pools separately at noon and 1 AM. Inspect small objects and occlusion against PRP. Include a sky-lit room, storm transition, dawn, dusk and DLC weather. A single night factor may miss cloudy or urban views. Record residuals before splitting presets.

For stealth use a stationary player in shadow then under a lamp, fixed pose, distance, gear, observer, facing and line of sight. Compare repeated player light samples and detection/time to notice with baseline and each variant. See [light measurement](../../f4se/plugins/visuals/night-vision-light/README.md#verification). Expect lower light and harder detection in previously ambient-lit shadow, a smaller effect under lamps and no noon exterior change. A darker picture alone fails this check. Use a real flashlight as positive control. Repeat with night vision and its auxiliary beam separately, checking readability, glare and detection before retuning them. Installation and the full list check follow review.
