# Night vision comparison

Build one IronManNightVision.esp at a time in an isolated xEdit workspace. The alternatives have the same filename and record order. Use a fresh game process and the same test save for each, with only that version loaded last. No game data ships here.

| Preset | Brightness multiplier (1 / 2 / 3) | Base add | Contrast | Saturation | Intent |
| --- | --- | --- | --- | --- | --- |
| soft | 1.50 / 1.95 / 2.45 | 1.25 | 1.04 | .62 | Keep more original color and open shadows |
| contrast | 1.68 / 2.20 / 2.85 | .55 | 1.29 | .30 | Strong green phosphor, darker shadow separation |
| dim | 1.12 / 1.36 / 1.65 | .18 | 1.10 | .43 | Cooler green, least lift near bright lamps |
| mw-blue | 1.45 / 1.90 / 2.45 | .20 | 1.35 | .05 | Deep blue-cyan with darker shadows, from a Modern Warfare reference |
| mw-teal | as contrast | .55 | 1.29 | .05 | Teal, from the same reference |

These are comparison candidates. Dim reduces the risk of clipping but has no highlight roll-off control. Add increases by 25% of the base per step. [prepare.py](prepare.py) holds the tint and gain values. Preserve the existing HDR response for this comparison so changes in exposure do not confound changes in grading. The former blue X12 NV settings join the green comparison. The black WestTek outro and clear CS5 outro retain their original color behavior.

## Generate with Run-xEdit.ps1

For a mixed-color build, repeat `--color SOURCE=COLOR` when generating the plan. The color names are `soft`, `contrast`, `dim`, `mw-blue`, and `mw-teal`. Use the source plugin filename from the `origin` column of [targets.tsv](targets.tsv), or use `night-person` and `shared-scope` for the two Fallout4.esm sources. A shared filter has one assignment for all its users. Assignments change the tint and leave the base preset's brightness, contrast, and saturation in place.

For example, pass `-Colors @('WestTekTacticalOptics.esp=mw-blue','BPDRiot.esp=contrast')` to the function below. Other sources use the base preset. A build without assignments still generates the same plan as before.

Use the project's heavy slot procedure first. The runner does not acquire it. Start in this folder with Python 3 and a fresh disposable FO4Edit installation per run. Supply absolute paths to that executable, the isolated Data folder (all masters and the audited plugins), its matching enabled plugins.txt, the shared tools folder containing Run-xEdit.ps1 and ClaudeMasters.pas, and a new scratch directory. Keep all paths outside the live setup. The input list must omit IronManNightVision.esp. Do not use a partial load.

```powershell
function New-NightVisionComparison {
  param(
    [Parameter(Mandatory)][ValidateSet('soft','contrast','dim','mw-blue','mw-teal')][string]$Preset,
    [Parameter(Mandatory)][string]$XEdit,
    [Parameter(Mandatory)][string]$Data,
    [Parameter(Mandatory)][string]$Plugins,
    [Parameter(Mandatory)][string]$Tools,
    [Parameter(Mandatory)][string]$Work,
    [string[]]$Colors = @()
  )
  $ErrorActionPreference = 'Stop'
  $scripts = Join-Path (Split-Path -Parent $XEdit) 'Edit Scripts'
  $pas = Join-Path $scripts 'IronManNightVision.pas'
  $esp = Join-Path $scripts 'IronManNightVision.esp'
  $report = Join-Path $scripts 'report.txt'
  foreach ($file in @($Work,$pas,$esp,$report,(Join-Path $scripts 'night-plan.tsv'),
                      (Join-Path $scripts 'ClaudeMasters.pas'))) {
    if (Test-Path -LiteralPath $file) { throw "Expected a fresh location $file" }
  }
  New-Item -ItemType Directory -Path $Work | Out-Null
  Copy-Item -LiteralPath .\IronManNightVision.pas -Destination $pas
  Copy-Item -LiteralPath (Join-Path $Tools 'ClaudeMasters.pas') -Destination $scripts
  $colorArgs = foreach ($assignment in $Colors) { '--color'; $assignment }
  python .\prepare.py $Preset $scripts @colorArgs
  if ($LASTEXITCODE -ne 0) { throw 'Plan failed' }
  & (Join-Path $Tools 'Run-xEdit.ps1') -XEdit $XEdit -Script $pas -Data $Data `
    -Plugins $Plugins -Temp (Join-Path $Work 'Temp') -Backup (Join-Path $Work 'Backup') `
    -Report $report -Log (Join-Path $Work 'run.log') -TimeoutSec 600 -NoBuildRefs
  if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $esp)) { throw 'Reject this run' }
  Copy-Item -LiteralPath $esp,$report -Destination $Work
}
New-NightVisionComparison -Preset soft
```

Answer the path prompts. Repeat with contrast and dim in separate fresh workspaces. The script uses direct links and WinningOverride, so the reverse reference cache is unnecessary. Require exit 0, RESULT: OK, final DONE, no FAIL, and a newly written ESP. Reject any partial output and inspect the private report if the plan, input names, key checks or master checks fail. Do not publish reports or generated files.

## Acceptance checks

* Run `python -m pytest -q` here. Tests cover the offline plans and inventory. They do not execute Pascal.
* Reopen each result with its masters and check for errors. Expect 39 IMAD overrides, two new IMADs and two MGEF overrides. Compare to the immediately preceding winners. Check all six cleared curves at **every** key, including the WestTek negative times. DoF strength and vignette radius/strength are zero. Inert distance, ranges, flags and radial ramps stay intact. Compare duration, animation flag, key times, NAM3 and the original editor IDs. Check the four changed VMAD links and no other effect edits. Confirm the original shared transitions and excluded thermal records have no patch overrides.
* On the PC compare identical views before and after, with the auxiliary light fixed or off. Frame dark doorways, fine texture at screen corners, bright bulbs against shadow, and sky. Pan quickly, focus near and far, enter a bright interior and return to darkness. Capture initial and settled exposure. Check each WestTek step on goggles and power armor, riot helmet, Night Person including Far Harbor, scope families and scripted modes. Check toggles, release, stacking and laser visibility. Compare riot thermal entry, loop and exit to baseline. Check shared scope blur separately. No rendered results or runtime compatibility claims yet.

See [findings](FINDINGS.md) for coverage, evidence and limits.
