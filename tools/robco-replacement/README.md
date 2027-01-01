# RobCo replacement

Build IronManRobCo.esp last from a fresh, complete load. Expect 13 overrides and no new forms. The two link-only rows resolve AnimsReloadReserve and ClothesHornRimmedGlasses. Four ARMO rows clear biped bits. Two WEAP rows add one missing keyword apiece. Six LVLI rows each add one pair of glasses at level 1, count 1, chance none 0. One FLST row adds the same glasses to the scrap list. No hidden SVD or aim rules.

EVAC is light. The low 12 bits of 046001 identify local 000001. The server comparison found these glasses in all six lists and the scrap list only with RobCo enabled. TacticalReload.esm is a full master, so its missing 001ED7 is not shortened.

## Refresh after an audited order change

Run `python prepare.py --refresh SNAPSHOT_FOLDER` here with matching manifest.tsv, plugins.txt and loadorder.txt. Review the diff and run the tests. This updates inputs.json and the two position columns. It does not approve changed record values or update winner names. Verify the installed profile and re-audit rule coverage before accepting a refresh. Keep the snapshot outside the repository.

## Isolated build

Run `python -m pytest -q` in this folder. These tests exercise preparation and inspect the plan and Pascal source. Only the owner runs xEdit under the project's heavy slot procedure. Use a fresh disposable FO4Edit installation, isolated Data with all masters and enabled plugins, and matching New Features plugins.txt and loadorder.txt. Remove any earlier output from the isolated inputs and both lists. Use absolute paths and the shared tools from the [night vision procedure](../night-vision/README.md). Keep generated files private.

```powershell
function New-RobCoReplacement {
  param(
    [Parameter(Mandatory)][string]$XEdit,
    [Parameter(Mandatory)][string]$Data,
    [Parameter(Mandatory)][string]$Plugins,
    [Parameter(Mandatory)][string]$LoadOrder,
    [Parameter(Mandatory)][string]$Tools,
    [Parameter(Mandatory)][string]$Work
  )
  $ErrorActionPreference = 'Stop'
  $scripts = Join-Path (Split-Path -Parent $XEdit) 'Edit Scripts'
  $pas = Join-Path $scripts 'IronManRobCo.pas'
  $esp = Join-Path $scripts 'IronManRobCo.esp'
  $report = Join-Path $scripts 'report.txt'
  foreach ($file in @($Work,$pas,$esp,$report,(Join-Path $Data 'IronManRobCo.esp'),
                      (Join-Path $scripts 'targets.tsv'),(Join-Path $scripts 'robco-order.txt'),
                      (Join-Path $scripts 'ClaudeMasters.pas'))) {
    if (Test-Path -LiteralPath $file) { throw "Expected a fresh location $file" }
  }
  New-Item -ItemType Directory -Path $Work | Out-Null
  python .\prepare.py $Plugins $LoadOrder $scripts
  if ($LASTEXITCODE -ne 0) { throw 'Order check failed' }
  Copy-Item -LiteralPath .\IronManRobCo.pas,.\targets.tsv -Destination $scripts
  Copy-Item -LiteralPath (Join-Path $Tools 'ClaudeMasters.pas') -Destination $scripts
  & (Join-Path $Tools 'Run-xEdit.ps1') -XEdit $XEdit -Script $pas -Data $Data `
    -Plugins $Plugins -Temp (Join-Path $Work 'Temp') -Backup (Join-Path $Work 'Backup') `
    -Report $report -Log (Join-Path $Work 'run.log') -TimeoutSec 600 -NoBuildRefs
  if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $esp)) { throw 'Reject this run' }
  $lines = Get-Content -LiteralPath $report
  if ($lines -match 'FAIL' -or $lines[-1] -ne 'DONE' -or $lines -notcontains 'RESULT: OK') {
    throw 'Reject this report'
  }
  Copy-Item -LiteralPath $esp,$report -Destination $Work
}
New-RobCoReplacement
```

For manifest d3173494, prepare.py checks seven official masters and 491 enabled plugins against the audited SHA-256 digest. It uses case-folded names joined by LF, UTF-8 without BOM or final newline. The script compares all prepared names to the actual load. The last two table columns give one-based positions in this list, independent of runtime FormIDs. It checks origin, signature, local ID, winning file, editor ID where supplied, deletion state and affected old values before creating the output. An unrelated keyword substitution at the same count is preserved if the target keyword remains absent. The digest checks names and order only. Verify the profile and plugin versions independently.

## Owner acceptance and rebuild

* Reject any failed run and discard the workspace. Try a partial load and an altered last target in disposable inputs. Both must fail before creating the ESP.
* Reopen the new light plugin last, check for errors and verify required masters, including TacticalReload.esm and Enhanced Vanilla Armor and Clothing.esp. Check all links and compare against the immediately preceding winners. Expect exactly 13 overrides with unchanged IDs. Verify the four masks, two keyword additions and seven glasses additions. Compare list flags, prior entries, counts and links. Require one glasses entry per list. Check that copies preserve all unrelated fields. The six base lists use local ID, signature, origin, winner, capacity, link and absence checks because their editor IDs and exact original counts were unavailable in staging. Reject any unexpected difference.
* Repeat from fresh inputs and compare records. Rebuild after balance, armor slot or order changes. On drift, audit the new winners, including previously redundant rules, before updating the table, order digest, script guards and tests. Never use the old output as input.
* Compare in game against the previous behavior, including armor combinations, tactical reloads and any reliance on instance data creation. Installation and full checks belong to the owner.
