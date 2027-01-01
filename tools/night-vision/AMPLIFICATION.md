# Light amplification trials

## What the plans change

All six inherit `mw-teal` gain, tint, saturation, contrast and blur removal. The two lift trials use half and all of the original West Tek brightness adds by strength. These are absolute replacements for teal's 0.55 / 0.6875 / 0.825 across graded targets. Other equipment at strength 1 gets the first value. Black and clear exits retain their grading.

HDR pairs below are multiplier and add at active keys. The audited West Tek steady filters start at threshold (1, 0.5), scale (1, 4), target min (1.2, 0) and max (1.4, 0). Other profiles differ. Each trial replaces only the selected pairs, including any inherited adds. IMAD 02/42 controls threshold, 03/43 scale and 04/44 plus 05/45 the two target bounds. Speed and radius (00/01 and their adds) stay unchanged. See [channel definitions and limits](FINDINGS.md). The existing Pascal Tune procedure checks each addressed key's time and old value before writing.

## Predictions in test order

These are hypotheses. Start with the combination for potential benefit, then isolate lift and glow. Keep the strongest global lift last as a stress test.

| Preset and change | Bright source | Lit surface | Dark corner | Risk |
| --- | --- | --- | --- | --- |
| 1. `teal-mix` half lift plus all three HDR trials | Stronger halo | Brighter pool if exposure helps | More visible texture | Combined haze and IR can whiten the gun |
| 2. `teal-half` add 3.5 / 7 / 11 | Brighter core until clipped | Pool and surroundings both lift | Shadows open | Lower relative contrast and visible noise |
| 3. `teal-threshold` (0.7, 0) | More pixels may glow | Bright reflections may join halo | Little direct change | Sky and barriers may bloom too |
| 4. `teal-scale` (1.5, 5) | Stronger existing glow | Little change below threshold | Little change away from spill | Glare may hide edges without helping the pool |
| 5. `teal-target` min (1.5, 0), max (1.75, 0) | May brighten after settling | Exposure may lift pool | May reveal detail | Response could reverse, pump or clip highlights |
| 6. `teal-full` add 7 / 14 / 22 | Core may saturate | Large global lift | Blacks may turn grey | Washed scene, amplified noise and white weapon |

The schema and writer establish editable curves. They cannot establish whether this renderer consumes them. A prior interior exposure test elsewhere showed no change in two rooms. It did not test these IMAD pairs. If isolated HDR trials match teal within repeat variation, verify the winning records and active effect first. Compare mix to half as a cross-check. A null result only bounds these settings in these scenes. A fallback plugin would need a verified render-stage control over exposure or bright-pixel extraction and bloom, gated by active NV with state restored on exit and reload. A global grade cannot distinguish flame from an equally bright cold light. Source-specific work and gameplay light changes are outside this trial.

## PC comparison for the project team

1. After the play hold, follow [the isolated build and acceptance steps](README.md) for each named preset. Require a clean xEdit report and reopen with masters for Check for Errors. Compare 39 overrides, two copies, two effect overrides and four redirects. Inspect HDR paths, active values and neutral ends against the plan, including intro and release. Reject unexpected changes. Use only one comparison ESP last per fresh process.
2. Use the same test saves, camera, FOV, time, weather, load order, weapon and gear. Record darkness and IR versions. Start with West Tek strength 1. For **every row** capture NV off, today's `mw-teal`, then `teal-mix`, `teal-half`, `teal-threshold`, `teal-scale`, `teal-target`, `teal-full`. Record the MCM setting even when NV off disables IR. Keep the power armor flashlight on throughout.

| View | IR brightness in MCM | Keep in frame |
| --- | --- | --- |
| Power armor | Full | Lens, halo against sky, ground pool and adjacent ground, near barrier and gun |
| Same armor | Half | Exactly the same crops |
| Same armor | Zero | Exactly the same crops |
| Lamp | Zero | Bulb, lit wall, unlit wall and shadow detail |
| Fire | Zero | Flame, lit floor and nearby dark texture. Sample several frames for flicker |
| Dark room without a source | Zero | Door frame, textured corner and gun |

3. Capture lossless frames on toggle and after the same settling interval (start with 5 s, extend all if still adapting). Repeat teal to estimate drift. For each fixed crop compare mean saved sRGB luma (0-255, same method throughout), source peak, clipped area, halo/background and pool/adjacent ratios. Record both means for each ratio and skip division near zero. Check corners for detail and noise. Compare full to zero within each filter for IR washout, then filters at fixed IR. A uniform lift can reduce contrast. Prefer a brighter source **and** pool versus off with better separation than teal beyond repeat variation, readable shadows and no blown gun or broad haze.
4. Check strengths 2 and 3 for clipping, pan from bright to dark and back, and check release, thermal and scope behavior per README. Repeat finalists after darkness and IR changes, keeping each comparison on one configuration. Keep pictures and reports private.
