# DLC entry suppression

Build IronManDLCOff.esp as a light override patch. No game data included. Read [the findings and risks](FINDINGS.md) before testing. This is a new-game candidate. The previous test build suppressed the probed stories but lost PRP data. The rebuilt patch passed xEdit validation after reopening. Repeat the checks for each input change.

## Placed references and parent records

The 188 planned edits still include 24 placed references. Removing those rows would leave 164 edits. I checked whether each group has an equivalent quest or story node gate.

| Owner | Placed paths | Why retain the reference edit |
| --- | --- | --- |
| Robot (2) | Stage 2300 and Mechanist transmitter | A stage trigger and an already enabled transmitter can act independently of startup. |
| Coast (9) | Eight stage volumes and the MQ02 approach trigger | The Diamond City node only covers the location handler. It does not control entry into these volumes. |
| Vault (5) | Both consoles, door trigger, PA trigger and 0053E7 | Disabling the door quest at startup does not prevent activation or a direct stage call. No equivalent gate was established for the unnamed reference. |
| Park (8) | Two monorail controls, two transmitters, Harvey, Gage and two MQ00 stage triggers | The Transit Center event and radio manager do not guard direct activations, local scenes and both signals. |

No equivalent parent-free route was established from the source. The earlier game probes included the reference edits and did not isolate their effects. Keep the tested suppression paths until direct travel and activation have been tested.

For each selected REFR the script follows its source groups to the enclosing CELL and optional WRLD. It creates shallow overrides and assigns their full record fields without copying child groups in world-then-cell order before copying the reference. Shared parents are copied once. The source is the last loaded override excluding this output, even during final validation. No parents are requested by a build with only cages and machines off.

After master cleanup and before opening the output stream the script checks every CELL and WRLD, including unexpected automatic copies. It compares identity, flags, form version, ordered fields, resolved links and leaf values with the preceding winner. The comparison uses xEdit's parsed fields. xEdit regenerates the trailing WRLD offset and cell size tables (OFST and CLSZ) for this file on save. Never import PRP file offsets. Recheck the map image, map dimensions and all other world fields after reopening. Serialized sizes, file-local indices and revision metadata are excluded from payload comparisons. Reject a failed run and discard the entire disposable workspace without saving. Never install an in-memory partial file.

Load the complete list including PRP. Parent winners and their referenced forms can require additional masters such as prp.esp. Keep required dependencies after cleanup and reject unexplained masters. A winner can supply data without remaining a master if no surviving link requires it. Rebuild when PRP or the winning load order changes.

## Build in a disposable copy

Use the project's heavy slot procedure. Keep the live list untouched. Prepare a fresh FO4Edit workspace, a matching Data folder with official localized string tables, and plugins.txt covering the base game, all six masters, UFO4P, REFramework and TMR. Omit the whole DLC Timing mod and any previous output. Check for residual loose replacements and SEQ files. Use the project's shared Run-xEdit.ps1 and ClaudeMasters.pas. Do not load a subset.

In [switches.ini](switches.ini), off suppresses content and on omits that DLC's edits. Rebuild from clean inputs for each change. All on means omit the ESP. Restoration requires a new game for reliable startup. Timing is a single mod and stays absent even with individual stories restored.

Run from this directory with absolute paths supplied to the prompts. Use a new work folder and fresh Edit Scripts folder each time.

```powershell
function New-DlcPatch {
  param(
    [Parameter(Mandatory)][string]$XEdit,
    [Parameter(Mandatory)][string]$Data,
    [Parameter(Mandatory)][string]$Plugins,
    [Parameter(Mandatory)][string]$Tools,
    [Parameter(Mandatory)][string]$Work
  )
  $ErrorActionPreference = 'Stop'
  $scripts = Join-Path (Split-Path -Parent $XEdit) 'Edit Scripts'
  $pas = Join-Path $scripts 'IronManDLCOff.pas'
  $esp = Join-Path $scripts 'IronManDLCOff.esp'
  $report = Join-Path $scripts 'report.txt'
  foreach ($item in @($Work,$pas,$esp,$report,(Join-Path $scripts 'dlc-plan.tsv'),
                      (Join-Path $scripts 'ClaudeMasters.pas'),(Join-Path $Data 'IronManDLCOff.esp'))) {
    if (Test-Path -LiteralPath $item) { throw "Use fresh paths. Found $item" }
  }
  New-Item -ItemType Directory -Path $Work | Out-Null
  python .\prepare.py $scripts
  if ($LASTEXITCODE -ne 0) { throw 'Plan failed' }
  Copy-Item -LiteralPath .\IronManDLCOff.pas -Destination $scripts
  Copy-Item -LiteralPath (Join-Path $Tools 'ClaudeMasters.pas') -Destination $scripts
  & (Join-Path $Tools 'Run-xEdit.ps1') -XEdit $XEdit -Script $pas -Data $Data `
    -Plugins $Plugins -Temp (Join-Path $Work 'Temp') -Backup (Join-Path $Work 'Backup') `
    -Report $report -Log (Join-Path $Work 'run.log') -TimeoutSec 600 -NoBuildRefs
  if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $esp)) { throw 'Reject output' }
  $lines = Get-Content -LiteralPath $report
  if ($lines[-1] -ne 'DONE' -or $lines -notcontains 'RESULT: OK' -or ($lines -match '^FAIL:')) {
    throw 'Reject incomplete run'
  }
  Copy-Item -LiteralPath $esp,$report -Destination $Work
}
New-DlcPatch
```

Run `python -m pytest -q` for offline inventory and switch checks. Default expected counts are 24 robot, 13 cages, 47 coast, 2 machines, 12 vault and 90 park. Reject stale inputs, unexplained masters, partial results or missing records. Keep reports and binaries private.

Reopen the result last, check for errors and compare each override with the preceding winner. Verify ESL flag, no new or deleted forms, no Timing master, no item, recipe or list edits. Treat the 188 default targets and their parents as separate counts. The rebuilt patch contains 13 distinct CELL and three WRLD overrides. The earlier failed build lost PRP data and changed compression on an IronManPowerArmor cell. Require zero unexpected differences after reopening. Check VISI, PCMB, XPRI, XCRI, MHDT, compression, Commonwealth ICON and the Nuka-World height data. Inspect OFST and CLSZ in all worldspaces, including the Coast. Serialization may regenerate offsets and cell sizes after the in-memory guard runs. Investigate any differences before accepting the file. Compare links by resolved form ID, even if the display name changes. Compare against [triggers.tsv](triggers.tsv). Same-filename input changes still need manual review. Confirm node membership before accepting an updated list.

* 59 startup quests clear only DNAM bits $0001 and $0010. Preserve other flags, aliases and VMAD.
* 95 story nodes and eight individual event quests append GetLevel = -9999 as an impossible AND. Confirm CITC where applicable and ensure event conditions appear under Story Manager Conditions after NEXT, outside dialogue conditions. A trailing OR gets a false operand before the final AND. Inspect the seven such nodes including DLC01RESceneQuestsUrban.
* Two workshop quests apply that guard only to the listed stage log entries. Confirm all other initialization is intact. 24 placed references gain Initially Disabled only. Check enable parents, persistence and linked references in the reopened file.

Field reference for review is [xEdit's Fallout 4 definitions](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsFO4.pas). The post-NEXT array in particular needs an engine test.

## Server acceptance

Use a clean test copy with Timing removed and the generated patch last. Compare against another clean game without either mod and repeat with one switch on at a time. Do not use an existing save. Record version, load order, switch values, command responses, journal, radio stations and map at every checkpoint. Send console lines individually through the bridge. Confirm commands succeed. Use `help "DLC01MQ00" 4 QUST` or the winning load-order ID from xEdit when an editor ID fails to resolve.

1. Finish character creation, leave the vault, change locations twice and allow at least 310 real seconds for delayed scripts. Capture `sqt`, `sqv DLC01MQ00`, `getstage DLC01MQ00` and `sqs DLC01MQ00`. Repeat the last three commands for each probe below. Check running state as well as stage, since stage 0 alone proves little.
2. Use `player.setlevel 15`, then 20, 30 and 80 in ascending order. Confirm with `player.getlevel`. Cross interior/exterior boundaries at each level. Use normal waiting in 24-hour increments for seven days, moving between cells daily. Check `show GameDaysPassed` before and after. Save and reload at day three. Record objectives, notices, broadcasts, encounters and any new map visibility.
3. On a separate branch of the test save advance the base story through MQ105 stage 1000 and check `getstagedone MQ105 1000`. For a disposable accelerated probe use `setstage MQ105 1000` and record that it skips normal progression. Enter and leave Diamond City. Visit the caravan area, Nakano residence, Quincy Quarry and transit center both below thresholds on a fresh run and at level 80. Test approaching, then interacting with door, radio, terminal and travel controls. Do not force-start DLC quests. Record direct interaction bypasses separately.
4. Travel multiple encounter routes in urban and rural cells, revisit after resets and compare ordinary raids and encounters with controls. Exercise cage capture, arena, builder recipes, logic gates, fireworks, vault devices and robot workbench access. Confirm no unsolicited tutorials or DLC attacks. Check workshop support still runs, including DLC02WorkshopAttackStarter and DLC05Init. Compare `sqs` with visible messages, as stage selection can still occur. Use `help "Harpoon Gun" 4 WEAP` and `help "Handmade Rifle" 4 WEAP`, then `player.additem <resolvedID> 1` for representative weapons, armor and workshop materials. Equip, fire, modify, build and power objects. Distinguish missing story unlocks from broken forms.
5. Expect stopped, unadvanced story probes and no new DLC signal, map reveal, quest or encounter. Verify the same routes can fire in controls. For a switch-on build only that group should return to the underlying winners. Reject regressions, investigate script errors and run the project's full check before release. Replace Timing and enable the patch together only after review.

| Group | Console probes |
| --- | --- |
| Robot | DLC01MQ00, DLC01MQ01, DLC01MQ01Radio, DLC01MQ01Caravan, DLC01MechanistRadio, DLC01REAssaultSC01, DLC01WorkshopBotRaiderAttack01. Check `getglobalvalue DLC01RobotAttacksActive` |
| Cages | DLC02WorkshopGunnerAttack01, DLC02WorkshopForcedAttackAbsorber |
| Coast | DLC03MQ00, DLC03MQ01, DLC03MQ02, DLC03MQ01Radio, DLC03MQ01ChangeLocationHandler, DLC03_V118_PearlRE |
| Machines | GameJamQuest and service stages in DLC05Init |
| Vault | DLC06MQ01, DLC06MQ01RadioBeacon, DLC06VaultWorkshopDoorHandler, DLC06MQ02 |
| Park | DLC04MQ00, DLC04MQ00Radio, DLC04MQ00Gunners, DLC04MQ00TransitCenter, DLC04MQ01, DLC04MasterQuest, NukaWorldRadioFix_RadioManager, DLC04RETravelCT01 |
