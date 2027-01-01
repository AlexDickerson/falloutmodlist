# Installed build releases

From this directory, run `python release.py plan.json full.json rerun.json` with the private plan and the aggregate game-check reports in chronological order. Omit reports while checking. Run `python -m pytest` for offline tests.

Use a copy of a build JSON outside the repository as the plan. Remove `results` and `rerun`. Set the date, current and previous profile IDs, the actual full check IDs and the installer verdict (`checking`, `good` or `failed and rolled back`). Use null for absent AI Tests or run IDs, and null for both previous secondary IDs if unavailable. A good verdict can include known failures.

Review the install record before entering changes. Match plugin version and build commit from each run against the PR, and compare generated plugins with the copied manifest by checksum. Merge dates alone cannot establish installation.

- Each change lists action, mod key, old version, new version, PR number and issue number. Use null for absent values.
- Pending entries list PR, issue and mod key. Use null for an unreviewed interval and an empty list for no confirmed omissions.
- Select notes by key. Add reviewed public names to `MODS`, explanations to `NOTES` and check IDs to `checks.txt`. Keep private source material out of all three.
- Current reports include explicit `skipped` rows. A skip cannot replace a measurement. Older plans may still list `skipped` IDs for demonstrably unavailable unknown rows or explicit skips. Other unknowns stay unrecorded. Later measurements supersede earlier ones.

For a mixed round with `--server-base`, set `run` to the PC full-check ID and `ai` to the verified synced base ID. Only rows marked as server results in that aggregate can use the base ID. Keep diagnostic results on other lists separate.

Review both output files under `builds/`. On main, the workflow validates each changed pair and creates or updates the release for its date and ID. Keep the pair for failed installs. To correct a release, regenerate the same pair and review the diff. The tag points to publication history, not a source revision shared by all installed plugins.
If there is no non-build Latest release, even a good build stays a GitHub prerelease. Otherwise GitHub can select it as the only stable release despite the explicit opt-out.
