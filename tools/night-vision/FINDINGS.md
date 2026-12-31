# Night vision audit

## Scope and evidence

The audited order comprises Fallout4.esm, DLCRobot, DLCworkshop01, DLCCoast, DLCworkshop02, DLCworkshop03, DLCNukaWorld and 504 manifest entries in order. All files were present, copied file sizes matched, all declared masters resolved earlier, and the manifest stayed unchanged through the reads. The manifest supplied filenames, mod names, sizes, checksums and copy times, with no explicit build identifier. This describes that snapshot only.

Resolve each record's local master index before comparing IDs. Walk the relevant top-level groups in order, expand compressed records, keep the last record per origin and local ID and drop deletions. There were 336 IMAD occurrences and 334 winners. Cross-check editor names and tint against all ZOOM links, direct MGEF image-space fields, hazard, explosion and camera links, and candidate form references in script properties on inspected records. Check attachment and effect names before classifying ambiguous scopes. Script-property evidence shows configured inputs. It cannot prove that a script ran.

* [targets.tsv](targets.tsv) lists 41 inputs (origin plus six hex digits), their winning plugins and an index into 26 distinct profiles. Every selected IMAD won in its originating file. The two copy rows supply templates only.
* [sources.tsv](sources.tsv) lists 99 references with source record, source winner and decimal offset within the subrecord. GNAM +8 is the zoom modifier. DATA +132 is the direct MGEF modifier. VMAD offsets identify object references in this snapshot, never patch offsets. Sibling properties expose other settings to the same script. Only IMADToApply identifies the selected level.
* [values.tsv](values.tsv) lists the audited inputs as numeric values. Header order is animatable, duration, radial target flag, center X and Y, DoF target flag, DoF flags and two reserved bytes. Scalar curves repeat time and value. TNAM tint and NAM3 fade repeat time, red, green, blue and alpha in native units. Counts follow from the number of keys. Preserve unused channels. Float values use nine significant digits for single-precision round trips.

| Channel | Meaning |
| --- | --- |
| BNAM / VNAM / NAM4 | Blur radius / double vision / motion blur |
| RNAM / SNAM / UNAM / NAM1 / NAM2 | Radial strength / ramp up / start / ramp down / down start |
| WNAM / XNAM / YNAM / NAM5 / NAM6 | DoF strength / distance / range / vignette radius / vignette strength |
| 00–07 | Eye adaptation speed, bloom blur radius, threshold, scale, target luminance min and max, sunlight scale, sky scale |
| 11 / 12 / 13 | Saturation / brightness / contrast |
| 08–10 and 14 | Unused in the FO4 definition |

Two-digit channels are the hexadecimal first byte of an IAD subrecord. Add 0x40 to a multiplier channel for the additive curve. See [FO4 definitions](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsFO4.pas#L10422-L10615) and [shared interpolators and cinematic order](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsCommon.pas#L378-L523).

## Who applies the picture

* Night Person uses PerkNightPersonEffectScript on Fallout4.esm 1E07A0 and DLCCoast.esm 05D118. LoopFX points at 1D16EA. IntroFX and OutroFX use 1E5DC3 and 1E5DC2. BPDRiot.esp 000ADA uses those **same** fades around thermal 000ADD. Only redirect the two Night Person winners to IronManNightPersonFadeOn and IronManNightPersonFadeOff. Leave both shared originals and the thermal script alone. The riot night effect 000ABB has its own 000ACC, 000324 and 000ACD.
* WestTek goggles 00080B / 000846 / 000847 and power armor helmet mods 000856 / 00085B / 00085C share keywords 00080C / 000842 / 000843. The PA versions also carry proxy enchantment 000859. Spells 0008E6 / 00084B / 00084C use effects 000815 / 00084E / 00084F whose VisualEffectImageSpace properties select 00080E / 000840 / 000841. No separate base PA green filter was identified. Targeting HUD, recon and inspection are different effects. The keyword-to-spell runtime selection remains to be observed. WestTek 000810 and 00080F have no confirmed direct caller here. Keep their timings and cover both defensively.
* 36 winning zoom records select Fallout4.esm 094636. McMillanCS5.esp 00083E selects it twice, via LoopFX and DATA, with its own 000845 and 000844 transitions. Its similar local 000846 has no confirmed caller. Cover it without changing that routing.
* 16 zoom links select 15 CW/Dak ScopeTargetingIR filters. Two more select SG550 0035F4 and SV98 0475A8. Include both GhillieGhost zoom filters by inference from their green-cyan tint, matching vanilla scope lift, radial strength .25 and DoF vignette. Check their intended appearance in pictures.
* AER15 effects 00014F–000151 and X12 effects 000111–000113 select three settings each. X12 previously used the same blue gain at all three levels. CazadorML 0000FC references 0000FB. No script replacement is needed.

## Exclusions and detection limits

| Origin | Untouched IMADs | Evidence |
| --- | --- | --- |
| SR2.esp | 000872 | ZM_SR2_Thermal 000871 and thermal enchantment 000873 on attachment 00086E |
| CombinedArmsNV.esp | 001F92, 002978, 047966 | Thermal zoom 001F8E, 002977 and 04796A respectively. The first two occur with thermal enchantments 00176A and 0479EE on winning attachments including 001F8F and 002976. The third is excluded conservatively by zoom identity. CombinedArmsEXPack.esp wins 001F92. |
| CombinedArmsNV.esp | 00176C, 0035FE, 0475AA, 0479ED | Explicit thermal filters |
| WestTekTacticalOptics.esp | 000811–000813, 00083F | Separate thermal family |
| BPDRiot.esp | 000ADD, 000ACB, 000ACE, 000ACF | Thermal and red hunter modes |
| American180nv.esp / ChineseStealthSuit.esp | 000272 / 0008B2 | Explicit thermal modes |
| Remington700.esp / Mossberg500.esp | 000162 / 0000B2 | ReapIR effects with zero green tint weight, outside this green pass |

The [laser rule](https://github.com/AlexDickerson/falloutmodlist/pull/340) can classify all four thermal-linked filters in the first two rows as night vision because their names contain NightVision. Conversely Night Person, its new fades and GhillieGhost do not match. Keep all existing IDs and leave that detector alone.

3dscopes.esp 006C89 supplies independent radial blur (.5) to CombatScopeBlurME and the controller quest. It is shared and may still blur a scoped view. Likewise Fallout4.esm 2041B6 is the shared warm recon filter. Neither is a dedicated NV target. Effect shaders exist for thermal highlighting, for example American180nv.esp 000275. The record audit found no confirmed separate green renderer. It cannot rule out overlays, asset effects, runtime form lookups or native drawing. No third-party executable analysis was performed.

## Exposure and optical limits

[Modern Night Vision for New Vegas](https://github.com/Stentorious/ModernNightVision-FNV/blob/main/NVSE/Plugins/Scripts/gr_ModernNightVision.txt) adjusts HDR traits including sunlight and bloom. The FO4 IMAD schema exposes sunlight and sky multiplier/add pairs, with no independent ambient scale. The different games' controls are not interchangeable. A field's presence does not establish its effect in this renderer or in an interior with no sunlight.

[ufd.Adaptive Night Vision](https://www.nexusmods.com/fallout4/mods/20545?tab=description) reports a minimum light output that becomes inconspicuous in bright scenes. It does not identify a reproducible set of coefficients. Eye adaptation speed and target luminance bounds are plausible controls for a separate exposure test. Existing 094636 already scales adaptation speed by 3 and both targets by 1.1 plus .4 at time zero. That is no guarantee of auto-gain. IMAD keys are time-based and expose no measured-light condition for switching tint off. Compare settled and transient brightness in both directions before claiming adaptation.

Brightness and contrast can approximate a grade. The IMAD has no arbitrary tone curve or LUT slot (the separate IMGS definition has LUT and tonemap fields). Bloom threshold and scale can suggest glow but cannot place a controlled halo around individual sources. There is no dedicated grain generator, tube mask texture, or new illumination in this record. Keep the light implementation separate. No external mod files are needed.
