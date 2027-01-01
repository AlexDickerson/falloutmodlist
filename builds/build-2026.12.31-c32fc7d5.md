**Good** · 2026-12-31 · New Features c32fc7d5

Good is the installer verdict. GitHub may label this a prerelease to keep it out of Latest.

- AI Tests · a30b2975
- Full check · 2d494e2b

The full check recorded a different ID from AI Tests. The cause is not recorded.

## Changes since b3e4d749

Previous AI Tests 1b25a954 · full check 1148ed9d

- Added Shootable Lights 0.1.0 · #378 · ALE-425
- Added Darkness (darker nights and interiors) · #379 · ALE-438
- Updated Magazines 0.8.0 → 0.8.1 · #350 · ALE-422
- Updated Prone 0.1.5 → 0.1.6 · #386 · ALE-427
- Updated Engine Fixes 0.15.0 → 0.16.0 · #387 · ALE-458
- Removed MCM Booster

Compared the copied plugin manifest and install records. A full mod inventory diff is not recorded.

Castle memory saves were refreshed separately at 20:42 ET, after these checks.

## Test results

91 pass · 18 partial · 2 skipped · 1 not recorded · 2 fail

Latest result per check, including 20 reruns.

- The M4/AK magazine material is missing or unreadable (ALE-435).
- The reload key sometimes gives no explanation for a refusal (ALE-463).
- Bullet time toggle and the appearance change need a different test setup.
- Flamer fire rate was inconclusive. The weapon never became ready.

**Fail**

- plugins
- rig-reload-refused

**Not recorded**

- flamer-rate

**Skipped**

- bullet-time-toggle
- interactions-sexchange

<details><summary>Partial (manual review remains) (18)</summary>

- armor-bench
- bench-opens
- bench-own-menu
- burst-others
- burst-switch
- chemistry-makes
- cooking-makes
- npc-small-guns-in-power-armor
- panel-pages
- radial-menu
- recv-semi
- rig-slow-reload
- sg-medium
- small-guns-in-power-armor
- tac-reload-g3-m9
- tac-reload-mp5
- tiers-knight-2
- us-palm-magazine

</details>

<details><summary>Pass (91)</summary>

- animation-sets
- area-cells-list
- area-cells-save
- area-cells-standard
- area-cells-time
- bench-build
- bench-loose-mod
- brotherhood-no-power-armor
- burst-aiming
- burst-kept
- burst-key-during
- burst-low
- burst-one-left
- burst-pull-during
- burst-quick-pulls
- burst-third-person
- burst-three
- burst-two
- burst-two-key-during
- damage-change-clothes
- damage-explosion
- damage-mixed
- electric-damage
- enemy-stats
- explosion-armor
- few-magazines
- flash-barrel
- flash-devices
- flash-redrawn
- flash-swap
- game-settings
- gauss-in-power-armor
- grid-is-5
- health-500
- health-bare
- health-heavy
- health-level
- health-medium
- interactions-fuel
- interactions-glass
- interactions-loaded
- loadouts-boss
- loadouts-guns
- loadouts-no-power-armor
- magazine-ammo-saved
- magazine-choice
- magazine-keeps
- magazine-pouch-ammo
- n-soon-after-every-pull
- pipboy-in-combat
- recipes-chemistry
- recipes-power-armor-repair
- recv-m4
- recv-mp5
- reload-key-again
- reload-key-laser
- reload-key-m4
- reload-key-mp5
- removed-suits
- rig-aid
- rig-given
- rig-grenades
- rig-magazines
- rig-panel-key
- rig-screen
- semi-after-quick-switch
- semi-quick-pulls
- sg-bare
- sg-slug
- sg-you
- shotgun-shells
- single-1887
- single-auto5
- single-repeater
- single-streetsweeper
- slots-from-pipboy
- slots-refused-in-power-armor
- stats-carry
- stats-pool
- stats-refill
- stats-save
- stats-sprint
- still-sights
- survival-needs
- test-kit
- test-kit-again
- tina-barrels-2
- util-load
- weapon-keys
- whalegun-barrels-2
- winchester-rounds

</details>

## Merged but not installed

- #380 · ALE-439 · DLC entry suppression (candidate patch absent from the copied manifest)
