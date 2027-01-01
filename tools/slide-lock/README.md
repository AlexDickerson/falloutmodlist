# Slide lock list

`build.py` finds the guns whose slide or bolt should stay back when they are empty, and writes `IronMan_SlideLock.txt` for the [Slide Lock](../../f4se/plugins/slide-lock) plugin.

It goes by each gun's own reload animation. If the empty reload shows the slide back from its first moments until late in the reload, the gun locks, and the place in that animation is where it locks. An open bolt gun is found the same way, with its bolt forward instead. An AK or an MP5 reloads with the bolt closed all along, so neither gets on the list.

```
python build.py <rows.json> <removal.json> <IronMan_SlideLock.txt> <folder with animations> [...]
```

- `rows.json` has a line per gun with the animation folder of its usual build (`k` plugin:form ID, `name`, `r.clip`). It comes from the survey of reload times. Guns added after that survey are in `more-guns.json`, in the same form.
- `removal.json` names the guns that leave the list (`whole_mods` and `removed_guns`).
- `hidden.json` names, per gun, the parts of its model that aren't seen while the slide is held: rounds in the magazine that the open slide would show.
- The folders hold copies of the mods' `wpnreload.hkx` files. `collect.py` makes them, on the PC with the mod list.

It prints the guns that reload with the slide closed, and the animation folders it has no copy of. Run it again after adding or removing gun mods or changing reload animations.

`hkx.py` reads the animation files. It needs nothing but Python.

## A reload selected by attachments

An entry in `more-guns.json` can name a `mag` array of magazine references and an optional `with` array of other attachments. Each reference is a plugin and its local hexadecimal form ID separated by a colon. Set `r.clip` to the selected reload folder and add the same folder to `folders.txt`. This entry replaces any default survey row for that gun.

The list repeats `|mag|plugin|form` and `|with|plugin|form` for alternatives. One active attachment from each specified group must be present on the equipped stack. A missing form cannot match. Old lines cover every build. The Thompson uses the FDrum clip with the drum and either vertical grip. Slide Lock hands off at 0.15 s, while the bolt is still forward.

For a temporary server measurement, add an empty `F4SE/Plugins/SlideLockTrace.txt` to the test overlay. The log then includes first-person WeaponBolt local Y, WeaponExtra1 and WeaponExtra3 local X angles in degrees, fire/charge/reload clip times and loaded rounds, including for unlisted weapons. Leave this file out of releases.

## A hammer that stays forward

Add a row to `more-guns.json` with the gun key, name and `"hammer": ["WeaponExtra1", 0, 0.35]`. These values give the bone, its forward rotation about local X in degrees, and the time in seconds when the empty reload takes over. Use a measured forward interval at least 0.15 seconds into the clip, before any lever or thumb movement. The generator keeps this row instead of inferring a bolt from the same gun. Give each unique its own row.

When the pivot also shifts, add `"position": [x, y, z]` in local game units. Leave this out for a hammer that only turns. A hammer can use `"with"` alone to require one of the listed frames. The GP100 and Killing Joke require their single-action frame. A missing frame cannot match.

The optional trace also reports the rotation of WeaponBolt and local position of WeaponExtra3. A missing node reads as -999 in the angle or bolt travel fields.
