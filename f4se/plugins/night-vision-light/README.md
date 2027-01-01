# Night Vision Light

A separate F4SE plugin for Fallout 4 1.10.163, F4SE 0.6.23 and Address Library. No gun, ESP, hotkey or filter edits. It follows the world camera in first person, iron sights and ordinary third person. This approximates infrared with a visible white spotlight while the goggles are active. Reflectance is still the game's.

MCM → Night Vision Light controls enable, brightness (0.65), range (1400 game units), full width (120 degrees) and shadows (on in the packaged settings). Shadows cost frame time. Without them light may cross walls. A quadratic angular falloff softens the edge. Settings reload when PauseMenu closes. The same keys work in Data/MCM/Settings/NightVisionLight.ini under [Light].

The active IMAD names follow Gun Lights at c9f07b4. Stopped and Off filters don't count. Thermal vetoes a simultaneous night filter, and so do four thermal sight filters that have NightVision in their names. Losing the camera, pausing, loading or entering a listed menu removes the light. The player update rechecks the current filters before making another. A HUD overlay is not a menu that interrupts play.

## Engine evidence

All observations below are static on 1.10.163 and UNVERIFIED in game. IDs are Address Library IDs. Hexadecimal addresses are relative to the executable.

* Gun Lights supplies the precedent for the chained player update (slot CF), menu sink, detached NiNode and TES active image modifiers at A0 (IsForm, stopped flag, editor ID). Console Bridge checks camera states. Site Markers casts world rays from the world camera. ID 384264 loads the ID 569647 scene graph then its camera at 140. ID 460613 uses camera column zero at 70 for forward. ID 170662 dots the light's same column with the direction to a sample at 285C14C. This camera is already in world coordinates. Only for a first-person eye or weapon node would we need to add player position as in 206778.
* The factory table (228366) is indexed by type at 151BAC. Both LIGH factory vtables (829991 and 1441402) have slot one at 3230C0, allocating 1C0 and calling the light constructor. One private template lasts for the process. ID 30546 reads radius at 14C, RGB at 150, flags at 154 (bits 10 and 14), exponent at 158, width at 15C, near at 160, attenuation at 170–178 and fade at 180. It passes the source and creation parameters to 1109421 at 3213D7, writes the retained wrapper to argument seven at 3213DF and returns the source at 3214DC. The scene global used by this call is 1327069. ID 1158402 matches the source at wrapper+B8 across three lists before removing it.
* ID 1060452 samples ID 216861 at E76D0E or E76DD8. Both scene lists (158 and 170) sum ID 170662. At 285BE79 it tests BSLight+17E and returns zero via 285C2D5 before attenuation, independent of cone orientation or occlusion. The source is dark until that flag is set. Other lights, ambient and directional terms stay intact. E76EA1 calls E460E0 to write process+10 → high+490. Detection ID 421115 reads target+300 → process via E460C0 at DCBCF8, copies to +14/+18, scales and caps +18 and passes it to perk entry 2F at +755. Enemy Awareness wraps this and other calls before ID 1267425 resolves detection. Its flashlight switch reads 426550 (player+C38), which this plugin never writes. [Flashlight Stealth Fix](https://www.nexusmods.com/fallout4/mods/76586) describes a detection perk. A separate check with the mod present is necessary.

* Free camera suspended player updates in the first server run. The fallback chains MenuControls slot zero (VTABLE 897854 → 12A7E90, receiver in RCX and queue in RDX), following Site Markers. It only removes a light. Main+24 is CommonLibF4's quitGame field. Diagnostic mod presence uses the same TESDataHandler filename lookup as Item Card Info and checks for a live compile index.
* ID 217873 walks TES+A0, calls virtual +158 and compares the modifier at +28. ID 1298537 reads flags at +24. ID 839543 compares current camera +28 to the state array at +E0. ID 206778 reads the first person eye at +B88. ID 121052 calls the node update virtual at +180 and checks its parent for the upward pass.

## Helmet offset and shadow checks (0.1.4)

Sideways (fSideCm, −40 to 40) and Up (fUpCm, 0 to 40) both default to 20 cm in the packaged settings. Without the configuration files the DLL falls back to 8 cm and shadows off. Saved MCM values take priority. Positive means right and up. Both modes use about 70 units per metre. Set both to zero for the original position. The logged eye is the unshifted world camera. The offset is the applied distance on each axis, after collision handling.

New engine use is **UNVERIFIED** on 1.10.163. No new numeric relocations. Evidence from this tree and CommonLibF4 e69da60:

* Site Markers ViewOf and Geometry::View project right and up with worldToCam rows 0 and 1 (NiCamera +120). Normalize each to remove projection scale. Like its Look routine, use bhkPickData, SetStartEnd, the projectile layer, parent cell Pick, HasHit and GetHitFraction. Here the short ray runs on player update, including in third person. As in Site Markers, check the hit object's reference with FindReferenceFor3D. Wall strafes also registered layer 36 (COL_LAYER::kCameraSphere) within two units of the eye. Retry only player and camera sphere hits, advancing half a unit and stopping after four picks. Unknown hits still limit the offset. bMeasure reports player and camera sphere hits, the smallest final ray fraction since the previous sample and the last collision layer within two units (−1 if none). This collision check does not change shadow casters. The ray extends six units past the mount. Allow two units of clearance, ease in near a hit and ease back out. Sudden obstructions override smoothing. This assumes a clear camera origin and collision geometry. It cannot detect missing collision or prevent unshadowed light crossing a surface.
* OBJ_LIGH selects bit 10 for a shadow spot instead of bit 14. Keep ID 30546's final argument false for shadows (assumed suppression switch), near distance 5 game units and float argument eight at zero. BSShadowLight has shadowDepthBias at +1D0, but OBJ_LIGH has no named bias. The mapping of that argument to bias and the effective bias are unknown. Leave renderer fields alone. Check close leaks and surface artifacts on PC.
* Require the returned BSLight's source to match and its IsShadowLight virtual (slot 03) to agree before enabling. A mismatch removes the dark light and disables retries for the session. BSShadowLight inherits the same exclusion field. ShadowSceneNode names +158, +170 and +188 non-shadow, shadow and special. Use the retained wrapper and source-based removal above, without walking mutable arrays. Removal can be queued. Check for residual light or accumulating wrappers after repeated toggles and load.
* The shadow list is dynamic. BSShadowLight has per-light map counts and storage, which do not establish a global limit. Treat the spot as competing for renderer resources. Test nearby lamp shadows with IR off/on in a crowded scene. Neither a cap nor displacement is confirmed.
* BSShadowLight exposes shadowCasters at +1B8, with no verified per-light player veto or safe point to edit that collection. I checked the light creation parameters, BSLight flags and BSShadowLight caster list for a way to exclude the player's gun and hands from this spotlight alone. First-person gun and hand participation is unknown. Third-person body and weapon may enter the cone between camera and player. Leave scene objects and other lights untouched. Test both views and sights.

## PC measurements (0.1.4)

With the teal filter, 20 cm right and up gave a visible ceiling fan shadow while keeping the rifle and hands readable. At 40 cm the rifle was nearly black outdoors. Two 600-frame samples per setting on an otherwise idle test PC, without the test frame limiter:

| Scene | Shadows off, median / p95 (ms) | Shadows on, median / p95 (ms) |
| --- | --- | --- |
| Red Rocket, 01:00 | 3.5 / 3.9 and 3.5 / 3.7 | 3.8 / 4.0 and 3.7 / 4.0 |
| Concord Speakeasy | 2.1 / 2.3 and 2.0 / 2.3 | 2.2 / 2.5 and 2.2 / 2.5 |

The normal test cap held both modes at 16.7 ms median. Logs confirmed the shadow mode and applied offset in both scenes. These comparisons do not establish a global shadow limit or rule out artifacts in other views.

## Verification

Set bMeasure=1 in [Light] for one sample per game second. Compare the same standing or sneaking player, view, observer and ambient light with the filter off, on and off again. Check the logged player value, source radius, dimmer, camera alignment, point contribution, Pip-Boy switch and observer detection. Repeat with shadows, thermal, pause, load and disable. Use a real flashlight as positive control. Inspect beam direction, softness, shadow leakage and cost on a rendering PC.
