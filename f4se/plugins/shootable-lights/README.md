# Shootable Lights

Experimental plugin for Fallout 4 1.10.163. Set `Enabled=0` on its own line in `Data/F4SE/Plugins/ShootableLights.ini` before launch to turn it off. Enabled by default. Use disposable saves while testing.

The player's fast missile rounds, including individual pellets, can hit an on-marked ceiling fixture in an interior. Beams, explosive projectiles and slow rounds are excluded. The impact must identify the fixture directly. Multiple contacts on one fixture in an update share a single lookup. A glowing bulb may remain.

The matcher projects rotated bounds into world space and allows 64 units sideways or above and 200 below. Thin wall, floor and ceiling panels can veto the segment from fixture to source. This is an obstruction estimate. It can miss irregular geometry or reject an opening. A second plausible owner vetoes the source. Up to three eligible sources are selected, preferring spot names, then horizontal gap and distance. The approach draws on the published Dynamic Candles matching concept. No external code or asset dependency.

Only the loaded light's dimmer changes. The game reference stays enabled, so GetDisabled alone cannot measure the result. The log gives the fixture and source IDs, obstructing panel or shared owner (zero means none found), dimmer changes and player light readings. Missing names, unsafe relationships or no eligible match leave the source alone. The cosave stores cell, fixture, source and base IDs. Removal leaves no persistent disable flag. Loading and resaving without tracking enabled can discard the shot history.

## Checks before use

Run the standalone tests in tests/Match.cpp with C++20 or later and assertions enabled. In game, compare the log with GetLightLevel before and after. Include negative shots, adjacent lamps and a lit room above or behind. Check save/load, immediate return, a real area reset confirmed by respawns, another save/load and removal. Verify the exact source receives a reset event. All engine assumptions marked UNVERIFIED require testing.
