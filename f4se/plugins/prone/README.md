# Prone

Experimental first-person stance for Fallout 4 1.10.163 and F4SE 0.6.23. No ESP, animation replacement, weapon list or saved plugin state. Use a temporary test profile.

## Controls

Y toggles from standing or sneaking and returns to that stance. Sneak requests crouch and Jump requests standing. A blocked exit leaves the player low. Sprint is suppressed. The normal weapon and Pip-Boy controls are left alone. Change the key, crawl input (35%), sway reduction (15%), recoil reduction (10%) and logging in MCM, then close the pause menu. Zero reduction disables that adjustment. No extra stealth modifier.

## Integration

- Requires the Engine Fixes build exporting the C function `bool EngineFixes_ProneViewReady()`. Without protection for both input and idle view, entry is disabled. Engine Fixes reads `bool Prone_BlocksThirdPerson()` from Prone.dll, a single atomic read independent of readiness. It must discard view requests through entry, crawling and recovery. This plugin never changes camera mode or the visible third-person skeleton. It releases the lock after recovery. Scripted views take precedence.
- Weapon Strength 0.5.1 reads optional C functions `float Prone_Sway()` and `float Prone_Recoil()` in its existing update. They return multipliers, 1 at rest. Older builds lack the steadiness benefit. Gun Inertia and normal sensitivity, spread and weapon settings are untouched.
- Only the measured human proxy is supported. Do not combine with another height or collision writer. The plugin uses a temporary proxy shape and leaves the controller's two shared shape slots intact. The biped pose is an approximation for combat queries, with the original limb shapes and orientations. It does not model a human crawling over uneven ground.

## Checks

Run the offline ProneTests target. In a disposable game enable height logging in MCM and inspect Prone.log. Camera and impact heights are relative to the player in game units. Collision is the proxy's full vertical extent in Havok units. Hits without impact data are identified separately.

1. Check missing and present Engine Fixes, both load orders and physical POV controls including holds, zoom and idle. Try entry in third person and across a forced scene. Verify the camera never reveals a prone pose or changes later on button release.
2. Repeat standing and sneaking entry, toggle, sneak and jump exits. Compare flat ground, stairs, ledges, slopes and low gaps. Check for penetration, falls and refused exits at different headrooms, including backing out. Check transitions into water, dialogue, VATS, workshop, furniture, terminals and power armor.
3. Compare incoming fire above and below cover and inspect logged heights, melee and blast results. Check aim, fire, reload while moving, grenades, switching, scopes, Pip-Boy and clipping across weapon types. Compare reduction sliders at zero and default.
4. Save low, reload, load a different save, fast travel and die. Verify collision, view controls and speed return. Compare with an unmodified run.
