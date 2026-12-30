# Enemy AI handover

State on 2026-12-30. Enemy AI work was paused on 2026-12-26 and is open again **only for tasks that say so**. [AGENTS.md](../../../AGENTS.md) applies in full.

## Where things are

| | |
| --- | --- |
| Plugin | [README.md](README.md) describes the behavior and the source files |
| Simulator, no game needed | [tools/ai-sim](../../../tools/ai-sim/README.md) |
| Tests in the game | [tools/ai-tests](../../../tools/ai-tests/README.md) and the [AI Tests plugin](../ai-tests/README.md) |
| The plays, as data | `tools/ai-tests/plays/plays.json` |
| Server copies | [tools/game-slots/SERVER.md](../../../tools/game-slots/SERVER.md) |
| `main` | 0.9.0: the last well-tested AI (0.8.17) plus the flashlight code |
| Unfinished work | branch `claude/two-doors-179819097725659` (draft PR 59), 0.9.6. On the server it passed a short crash check, `noise` 12 of 12 and `glimpse` 4 of 4 with the trial off. `two-groups` gave no result because the test itself was wrong (fixed 2026-12-30) |

The fallback build for play is 0.8.10.

## What the owner asked for

In their words:

- "Lets build for our smartest enemies, should be easier to dumb them down later than make them smarter."
- "Staying in one place without shooting back or otherwise disrupting enemies should be dangerous"
- "They should probably stop searching eventually, though after how long will need to be play tested"
- "just enough correct axioms that we can rapidly iterate and have some confidence that the approach will work close to as designed in game."
- The loop: write the play, change the plugin, run a test with the player acting as in the play, record it, "lay the reality over the intention and see what the delta is".
- "keep iterating until we've good signal on all the plays from the plan from in game runs"
- Judging: their own impression of a fight can be wrong, so "bias towards what your measure reliably". Report counts, not only pass or fail.
- Location awareness is per enemy, enemies share it after a delay or a shout, and a figure shows where you were last seen. Long range fights are for later.

Design rules that follow: an enemy knows only what it saw, heard or was told; the plan is called out; one job each; every play has a counter; each behavior has its own switch and odds. The numeric targets in the goals are our guesses, not the owner's.

The one time they played it (0.8.10): enemies hunt as a group, it feels fair, fights last about as long as they like.

## Results per play

All in the [killhouse](../../../tools/killhouse) with a scripted player. The build before this work (0.3.1) never made a coordinated entry (0 of 10) or a flank (0 of 4).

| Play (scenario) | Last result | Goal |
| --- | --- | --- |
| Shoot, then hide (`shoot-and-hide`) | 6 of 8 on 0.8.4. The hiding spot has since moved and has not been run | reached |
| Rush (`rush`) | 8 of 8 on 0.8.7 | reached |
| Quiet kill (`quiet-kill`, `body`) | alarm and four doors held 13 of 13, nobody heads for the player 11 of 13 (0.8.15, 0.8.17). On 0.8.24 the alarm was 6 of 8; the two misses had no friend within earshot | reached |
| Only two left (`last-two`) | both get back 8 of 8; cover fire 64% of 25 seconds (0.8.15) | reached, after lowering cover fire from 70% to 40% |
| Break contact (`vanish`) | two sides 7 of 8, rooms 8 of 8 (0.8.17); both 8 of 8 (0.8.24) | reached |
| Hole up (`hole-up`) | in through both doorways within 2 s: 65% of 168 fights on 0.8.17, 63% of 57 on 0.9.2 | **not reached, 70%** |

## Unsolved

1. **Hole up.** The slower pair starts late: after the go, some enemies stand or turn on the spot, about 90 degrees at a time, for 1 to 5 s (`bAnimationDriven` on, mover type 0, wanted speed 0). Those who set off at once don't turn. The cause is unknown. It goes with standing right at a wall; 0.9.2 did not show that the wall causes it. Cover walking is ruled out.
2. **0.9.3's changes and 0.9.5's per-group search are unmeasured.** 0.9.3: the squad's target follows newer sightings in the same room, and in fast tests each fight draws three changes by chance (keep 3 m from the player, wait off the wall, walk straight in) and logs a `trial:` line. 0.9.5: the 90 s search after a glimpse applies only to the group that saw the player (`src/GroupSearch.h`, a new hook).
3. The game sometimes freezes on quitting (seen 3 times). Cause unknown; the plugin was on no thread's stack in the one dump.
4. Two small crash risks, neither seen: the game may change "hold position" areas without the lock the plugin takes, and may free a combat controller just after the plugin reads its address.
5. Smaller: everyone joins a shout within 0.1 s (wanted: a short random delay each); about a third of shouts have no voice line; after gunshots alone enemies give up about 17 s after the last one; room searches don't skip places with no path; an enemy told to watch a door sometimes cuts through the room; no grenades in the plans; nothing is planned after the last room is checked.
6. In the simulator, when the player shoots back, more than two enemies die in one doorway in 45% of fights.
7. Outdoors there are no squad tactics, and only one building has been tested.

## Testing: what to trust

- **Sample size.** 57 fights per build misled us. To compare two variants, draw them by chance inside one build and use about 140 fights each. 8 runs show only whether something works at all.
- **Server numbers are compared with server numbers only**, at the same speed, on the same mod list. The server runs at normal speed (`fast.py` uses the PC). Calibration on 2026-12-30: the installed 0.9.0 got 128 of 168 (76%) in together and 92% cover-then-push on the server, against 65% and 91% for 0.8.17 on the PC. The PC figure was measured at 6 times speed, so this doesn't show why they differ. `hole-up` is now judged on the server, and 0.9.0's 76% is its baseline there, already above the 70% goal.
- The three-way trial switches on with `bTrial=1` under `[Awareness]`, in 0.9.6 and later. Set it in both the default `settings.ini` and the user `MCM\Settings\EnemyAwareness.ini`: a user file alone did not take effect on the server. `IRONMAN_FIXED_STEP` also switches it on.
- A scripted `noise` is a poor stand-in for being shot at. With Enemy Awareness off, a lone Gunner held cover and fired in 1 of 12 encounters after simulated noise and 21 of 22 after real trigger presses. The simulated noise was half the rifle's volume, so this doesn't separate loudness from the kind of event.
- On the server, AI tests may use all four copies while no server test is waiting; take the fourth [as a short claim of its own](../../../tools/game-slots/SERVER.md#enemy-ai-tests). On the PC, at most three copies for all AI tests together. With three copies at normal speed that is very roughly 1 `hole-up` fight a minute, so split long plans into claims under 45 minutes.
- Check the version in `EnemyAwareness.log` before believing a result.
- `report.py` reads wording in that log. Change both together.

## Engine facts and traps

From `Fallout4.exe` 1.10.163 unless marked as measured. IDs are Address Library IDs.

- **Sending an enemy somewhere:** shrink its combat area to a small sphere at the place; "Return to Combat Area" (52020) walks it there. See `src/Orders.cpp`. The enemy stops at the sphere's edge, so aim well past a doorway.
- **Never send an enemy to an unreachable spot or a wrong height.** When the walk ends with status 6 the game switches the area off (+0x2C) and never back on. The plugin switches it on again and picks another spot.
- The walk picks its goal when it starts (0x116EB40) and keeps it if the area moves; the plugin ends the walk when the order changes. Each new order costs about 2 s before the enemy moves, so few long walks beat many short ones.
- A place inside a doorway can stop being reachable for everybody until the game closes, more often after somebody stood there.
- Orders to places within about 2.5 m of the player failed half the time with straight walks.
- A combat group shares one record of the player (updated by 1122432). After the last sight or sound, enemies get the real position through walls for 10 s within 768 units.
- Noises made by an ally or friend of the listener are ignored (0xDABB50), so a noise from an enemy can't alert its friends.
- The game takes offense away from enemies the player isn't looking at (1468495); with the main raider and Gunner styles it drops to zero.
- A search ends when stealth points refill (1193510); a glimpse alone used the shorter wait, so they gave up after about 18 s.
- Squads that never properly saw the player walk at about 1 m/s and stand still much of the time. Left as it is.
- The player update, where the plugin thinks, runs on a worker thread, and so do F4SE tasks. Neither is the main loop's thread.
- Test enemies: reference IDs ending 805 to 80E are raiders (80C to 80E the outpost), 80F to 818 Gunners.
- Before 0.9.5, a sighting carried over when the killhouse swapped groups, which made the next run search long.
