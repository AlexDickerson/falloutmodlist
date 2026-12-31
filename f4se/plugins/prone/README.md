# Prone

Experimental first-person stance for Fallout 4 1.10.163 and F4SE 0.6.23. No ESP, animation replacement, weapon list or saved transforms. Use a temporary test profile.

## Controls

Y toggles from standing or sneaking and returns to that stance. Sneak requests crouch and Jump requests standing. A blocked exit leaves the player low. Entry needs ground contact. Once low, losing contact for less than 0.30 seconds is tolerated. Other interruptions still apply immediately. Sprint is suppressed. The normal weapon and Pip-Boy controls are left alone. Change the key, crawl input (35%), sway reduction (15%), recoil reduction (10%) and logging in MCM, then close the pause menu. Zero reduction disables that adjustment. No extra stealth modifier.

## Integration

- Requires Engine Fixes 0.15.0 or later with a build exporting the C function `bool EngineFixes_ProneViewReady()`. Without protection for both input and idle view, entry is disabled. Engine Fixes reads `bool Prone_BlocksThirdPerson()` from Prone.dll, a single atomic read independent of readiness. It must discard view requests through entry, crawling and recovery. This plugin never changes camera mode or the visible third-person skeleton. It releases the lock after recovery. Scripted views take precedence.
- Weapon Strength 0.5.1 reads optional C functions `float Prone_Sway()` and `float Prone_Recoil()` in its existing update. They return multipliers, 1 at rest. Older builds lack the steadiness benefit. Gun Inertia and normal sensitivity, spread and weapon settings are untouched.
- Only the measured human proxy is supported. Do not combine with another height or collision writer. The plugin uses a temporary proxy shape and leaves the controller's two shared shape slots intact. The slot-1 dynamic compound can have up to 0.050 Havok units of extra vertical padding within the supported human dimensions. The shortened shape follows its lower edge. Foreign shapes are rejected and expansion still requires clearance. The pose puts the head center at the eye in plan view and projects the other centers behind the camera along its heading. The torso target follows the chest offset on all three axes after the first chest sync. The biped pose is an approximation for combat queries, with the original limb shapes and orientations. It does not model a human crawling over uneven ground.

## Clearance and recovery

Every expansion checks the destination shape, including forced exits. If a low ceiling prevents full recovery during a bump or an interrupted view, the proxy stays short. A script can still override the camera. The normal third-person visual skeleton remains unmodified. On a clear exit the view lock normally waits for a biped update. If no sync arrives, it expires after half a second or 120 updates, once any pose writer has finished.

A shortened controller adds a one-byte IMPR record to the F4SE co-save. Keep the co-save with its save. The first compatible player update after load checks full clearance before the normal update. With room, the game resumes its ordinary stance. Without room, the plugin selects the short capsule and resumes prone when first person and view protection are ready. Older saves, missing co-saves and incompatible controllers cannot rely on this protection. Back out into open space before uninstalling or changing the view plugin.

## Impact tracing

Enable logging before game startup to install the optional missile contact observer. The log records impact positions relative to the player, projectile direction and velocity, player yaw, pose weight, and whether the contact was on the player. The projectile ID can be reused, and a single projectile can have multiple contacts or none. Compare player contacts with damage records. The periodic torso sample reads the output of the target function and does not count AI requests. Shape logs compare the proxy bounds with a fresh query of the selected controller shape.

## Checks

Run the offline ProneTests target. In a disposable game enable height logging in MCM and inspect Prone.log. Camera and impact heights are relative to the player in game units. Collision is the proxy's full vertical extent in Havok units. Hits without impact data are identified separately. While prone the log samples layer-8 transforms immediately after writing them. Forward is relative to the eye along the horizontal look direction and up is relative to the player origin, both in Havok units. The head center is set to 35 game units above the player origin to cover the eye and head aim point. Other centers stay at 0.32 Havok units. The separate head bounds line gives the vertical extent of the transformed collision shape in game units. Bounds alone cannot establish where projectiles hit.

1. Check missing and present Engine Fixes, both load orders and physical POV controls including holds, zoom and idle. Try entry in third person. Stay prone through a scene the player is part of: it must not end prone. Verify the camera never reveals a prone pose or changes later on button release.
2. Repeat standing and sneaking entry, toggle, sneak and jump exits. Compare flat ground, stairs, ledges, slopes and low gaps. Read the unsupported durations in the log and check for penetration, falls and refused exits at different headrooms, including backing out. Check transitions into water, dialogue, VATS, workshop, furniture, terminals and power armor.
3. Compare incoming fire above and below cover and inspect logged heights, melee and blast results. Check aim, fire, reload while moving, grenades, switching, scopes, Pip-Boy and clipping across weapon types. Compare loaded counts before firing, after firing and after reloading, standing and prone, stationary and moving. In Console Bridge use !press ReadyWeapon 0.1 to reload a drawn gun. Compare reduction sliders at zero and default.
4. Save both under a low gap and in the open, reload, load a different save, fast travel and die. Verify collision, view controls and speed return. Compare with an unmodified run.
