# Darkness audit

## Verified in the input snapshot

Read the seven official masters followed by 501 manifest entries. Matched overrides and links by originating master plus local ID, using the last record and excluding deleted winners. Inspected top-level interior CELL groups separately from worldspace blocks. Counts describe records, including test content. They do not measure active render paths. Field interpretation follows [xEdit's FO4 definitions](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsFO4.pas).

| Default build projection | Winners and coverage |
| --- | --- |
| 123 WTHR overrides | 55 base, 29 official DLC, 24 TrueStorms - Lightweight Lighting, 11 Lightweight Lighting, 4 TrueStormsFO4-NukaWorld |
| 414 CELL overrides | 335 PRP, 35 base, remaining 44 DLC and other plugins. Of 1,418 nondeleted interiors, omit 1,004 hidden cells without either a lighting template or an image space. |
| 36 new LGTM | All from Lightweight Lighting. 265 rooms inherit at least one of the three color groups, including 123 inheriting all three. |
| 80 new IMGS | 66 Lightweight Lighting, 11 base, 3 Far Harbor. 40 distinct weather night links and 42 unique interior targets (399 rooms), two shared across those sets. No invented fallback for missing links. |
| 0 LIGH or placed overrides | 1,222 winning light definitions, including 714 base and 86 Lightweight Lighting. No edits to placed bulbs, shadow flags, emissive materials or scripted lights. |

The script logs each source ID and winning file privately. Reconcile counts before testing. The snapshot includes development content. Regenerate for a changed order and check the master list before using outside that order.

### Sheet C outdoors

The comparison plan checks CommonwealthClear for both clear scenes and CommonwealthOvercast for cloudy Sanctuary. **TrueStorms - Lightweight Lighting.esp** wins both weathers. Their Night image spaces CW_ClearNIGHT and CW_OvercastNIGHT_May8 are won by **Lightweight Lighting.esp**. A location name alone would have pointed to the wrong Sanctuary weather. Both clear scenes share the same weather control, so they cannot be tuned independently through it.

Night NAM0 ambient and sunlight and the Night DALC axes are the scene-light edits. Fog, sky and PNAM clouds also contribute to the view. Of the weather winners, four have four time slots and the rest eight. Night is index 3 in both. Fourteen distinct night image spaces also occur in other time slots, as do six interior targets. Changing them globally would risk daylight. Only Night IMSP and the selected XCIM links point to adjusted copies.

### Why the previous interior test was inconclusive

* PRP contains 329 of the 332 Interiors Enhanced cells. It remains final on 328. IronManNewGuns wins USS Constitution after PRP. Loading the trial early loses most CELL edits. Loading it last replaces complete records. Both test rooms have different raw VISI, PCMB, XPRI and XCRI fields between trial and PRP. Raw reference indices can differ with master numbering. Across the trial, 63 winning cells have VISI absent from the trial and 57 have XPRI absent from it. This is a concrete preservation risk. It does not prove what changed an object's color.
* PRP wins both HubrisComics01 and SuperDuperMart01. Both use local ambient, inherit directional and fog colors, show sky and use sky lighting. Lightweight Lighting wins DefaultLightingBlueish for Hubris, ConcordMuseumTemplate for the mart and DefaultImageSpaceF4LUT for both. Across trial cells, 257 inherit at least one color group, 118 all three.
* The trial includes 48 templates **including both of these**, and two image spaces **excluding their shared one**. It changes local ambient and directional ambient colors in both and leaves sky lighting enabled. A theory that only local data changed misses the template edits. Counting nondeleted light references under these cells gave 316 and 171 respectively, including potentially disabled or conditional lights. Counts cannot tell which lamps were shining.

## Hypotheses to separate on the PC

Scene illumination can affect player light and stealth. Fog and postprocessing can change pixel means without a corresponding stealth response. Sky lighting may substitute weather-driven terms for local ones. Placed lights and emissives can dominate a crop. Both rooms' winning image space has distinct exposure bounds, so eye adaptation may also recover shadows. Eye Adapt Speed describes a transition. Changing speed alone would be a poor test of settled brightness. The influence of Middle Gray, exposure clamping, modifiers and the exact engine mix remain unverified.

Compare identical captures and player light with adaptation at 100 and localSky at 0, then 1. In the latter run the only flag change is clearing Use Sky Lighting on 25 interiors, including both targets. Expect greater local control even at midday. Check skylights, shafts, visible sky, shadow direction and transitions. Revert the switch if those regress. Then compare the exposure-only and combined runs in the [test plan](README.md). A change only after settling implicates exposure. A persistent bright pool with a darker corner suggests local sources. No game, xEdit or image-match result is claimed.
