# Small edits for Fallout 4

Review candidate for 1.10.163. Keep the originals installed until each replacement passes in a separate copy. No plugin or source assets ship here.

## What wins

Verified against the 501 plugin entries in manifest order and seven official masters. Checked TES4 master names and followed the affected base FormIDs through the overrides. **None of the eight is a declared master of any other scanned plugin.** No entire mod loses. For every base target below except the industrial parents, the named mod wins directly over Fallout4.esm. Removing it restores Fallout4.esm. New forms disappear with their owner. These findings cover records only. Loose files, archive contents, script lookups by name and existing saves were not audited. The effects below are predictions.

| Source | Record evidence and expected effect | Replacement decision |
| --- | --- | --- |
| Less Annoying Berry Mentats | MGEF 2486F7 checks player weapon and dialogue camera state. SPEL 2486F8 excludes current companions. Less highlighting while talking, holstered or near followers. | Require a drawn weapon and no dialogue camera. Exclude CurrentCompanionFaction. Keep the player and death filters. |
| Molotov Cocktail Nerf | EXPL 1D412E reduces force and direct damage and removes small stagger. The burning hazard remains. | Force 1, damage 5, no stagger, as the old mod. Leave radius, projectile, placed fire and timing alone. |
| Midnight Cult Fix | PACK 07265C gates WorkshopSleepAndGuard travel, with its own KYWD and 16-actor FLST exemptions. Aims to stop settlers congregating before bed. | Gate only Travel. Allow it for unique actors, actors without the workshop link, scenes, player conversations or actors outside the package location. Unique status approximates the named exceptions and can exempt more actors. No replacement keyword/list API. |
| CROSS Reduced Laser Smoke | ADDN 0A029A and 126024 replace regular and light-blue laser impact smoke models with smaller smoke. | Read a small muzzle puff path from vanilla ADDN 022B60. Check color, size and lifetime. No mesh dependency on CROSS. |
| No Industrial Smoke | 36 REFR winners suppress stack steam with disabled flags and inverted enable parents. PRP wins Commonwealth WRLD and all 11 CELLs. | Off by default. Optional flag-only trial on temporary vanilla steam references. See below. |
| Dogmeat Follow Behind | PACK 0604C5 changes six signed near, medium and far distance inputs on the ranging template. Dogmeat should trail the player. | Three negative distance pairs in template key order 1/5, 35/37, 41/43, defaulting to the old mod's values. Preserve radii, offsets and sandbox settings. |
| Less intrusive tutorial | Nine MESG winners turn eight cripple prompts (with and without Stimpaks) and PlayerDeathMessage into nonmodal notices. | Clear only Message Box and give notices three seconds. Retain winning localized text. |
| Dialogue Camera fix | Own start-enabled QUST with VMAD and own GLOB disable toggle. Intended to prevent forced rotation and repositioning during conversation. | Off only. Records alone cannot implement the camera behavior. Keep the quest, global and original script together, or separately develop and test a camera controller. No script inspection or parity claim. |

### Industrial smoke and PRP

There are **ten** cells with affected placements plus one parent-only Lynn Woods cell. Compared the vanilla and winning PRP CELL indexes against all 36 IDs. Zero appear as combined references in XCRI, all 36 appear in XPRI in both sets. XCRI has a mesh table followed by reference/mesh pairs. XPRI membership warrants a visibility test even without direct combined geometry membership. PRP does not override the individual placements. Removing the old plugin restores 36 enabled vanilla references without changing the winning parents.

The optional trial looks for only six vanilla stack steam MSTT bases in the specified cells, checks counts and sets Initially Disabled. It adds no enable parent. Verify the discovered IDs against the old plugin in a separate comparison. Reject any mismatch. xEdit can create parent overrides for nested records. Keep this output **before prp.esp**, with the rest of the order unchanged. Require PRP to win the world and every cell and verify unchanged XCRI, XPRI, VISI and PCMB. Reject changed parent winners or any extra children. If visibility or geometry changes, leave this switch off and keep vanilla smoke pending a separate targeted runtime suppression test on loaded emitters. Avoid globally replacing the six bases or disabling precombines.

## Build in a disposable copy

1. Use the full matching order and strings. Omit the old plugin for each enabled feature in this copy only. Keep disabled features' originals for comparison. Omit IronManSmallEdits.esp. Use a fresh Edit Scripts directory for each trial.
2. Place IronManSmallEdits.pas and edits.tsv there. Keep the eight rows in order, ASCII and tab-separated. Change enabled to 0 or 1. Settings hold policies, force/damage, a donor ID, cell=count pairs, distances or seconds. Start with defaults. Run `python check.py` alongside the matching table for preflight. All-off and scripted builds are rejected.
3. Apply the script once in FO4Edit to a loaded record. Initialize handles the whole build. It requires PRP and the audited post-removal winners. Stop and review on drift. Inspect report.txt beside the script. Require RESULT: OK followed by DONE, no FAIL and a fresh IronManSmallEdits.esp there. Close without saving other files. Discard partial runs. Keep logs and binaries private.
4. Run `python check.py report.txt` with that table. This checks logged requests only. Run `python -m unittest -v` here for synthetic switch and log tests. Neither executes Pascal or validates a binary.
5. Reopen the result in the copy just before PRP. Run Check for Errors and compare each column to the preceding winner. Require ESL flag, only Fallout4.esm as master, no new forms or deletions. Defaults should give 16 overrides (1 MGEF, 1 SPEL, 1 EXPL, 2 PACK, 2 ADDN, 9 MESG). No CELL, WRLD or REFR by default. Verify no unrelated field, text, condition, package input, model metadata or link changed. For Midnight check one five-condition OR group on Travel, location input 0, and unchanged waits, guard and sleep. For Berry verify both player checks run on reference 14 and the faction check runs on the subject.
6. Repeat one feature at a time and with each switch off. Verify disabled groups contribute nothing. Try a loaded original, unexpected winner and invalid switch. Each should fail without a usable output. Check external configs and script dependencies separately before removal. Never uninstall scripted content from an ongoing save for this test.

## Game-copy acceptance

Compare original, omitted and replacement runs from equivalent clean starts with fixed conditions. Console IDs below are base-game IDs. Use a fresh process per order.

| Feature | Probe and pass criterion |
| --- | --- |
| Berry | Use `help "Berry Mentats" 4 ALCH` then `player.additem <id> 1`. Take it near a companion, living stranger and corpse. Draw, holster, enter and leave dialogue. Only the living non-companion should glow while drawn outside the camera. Check expiration and Intelligence bonus. |
| Molotov | Find the weapon with `help "Molotov" 4 WEAP`. Throw at the same mark and read `player.getav health` before impact, immediately and after burning. Expect a smaller initial loss, no blast stagger and continued fire. |
| Midnight | At two staffed settlements use `set gamehour to 23` then let time cross midnight normally. Select workers and guards and use `GetCurrentAIPackage`. Watch bed use, guard posts, conversations and returns from outside the work area. Check named residents separately. Reject idle clusters or broken schedules. |
| Laser | Fire regular and light-blue variants at the same dark wall in single shots and bursts. Expect less obscuration, normal impact flashes and no missing meshes or lingering cloud. |
| Industrial | Compare `cow Commonwealth -9 7`, `cow Commonwealth 3 -1` and `cow Commonwealth 4 -23`. Use `prid 0018A337` then `GetDisabled`. Expect disabled only in the smoke-suppressed runs. Cross cell borders in both directions, turn quickly, check distant and close buildings, save and reload. Reject pop-in, holes or missing unrelated steam. |
| Dogmeat | Recruit normally. Select Dogmeat and sample `getdistance player` on a straight walk, sprint and stop. Check position visually, doors, stairs, elevators, combat and dismissal. Expect trailing without getting stuck or teleporting excessively. |
| Tutorial | Trigger each first cripple on a fresh save with and without Stimpaks. Check `player.getitemcount 00023736` first. Confirm readable notices without pausing or blocking controls. Test death and reload separately. |
| Dialogue | With the original installed use `sqv NoDialogueAutoRotAndForcedPos` and `getglobalvalue NoDialogueAutoRotAndForcedPos_ModDisabled`. Compare side-on conversations in both views, entry and exit, with a separate fresh run without it. The new ESP should never supply its forms. |

Field references used for review include [FO4 definitions](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsFO4.pas) and the [xEdit scripting reference](https://tes5edit.github.io/docs/13-Scripting-Functions.html). All xEdit and game checks remain pending.
