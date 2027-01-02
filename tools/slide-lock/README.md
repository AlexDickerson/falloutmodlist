# Slide lock list

`build.py` finds the guns whose slide or bolt should stay back when they are empty, and writes `IronMan_SlideLock.txt` for the [Slide Lock](../../f4se/plugins/gunplay/slide-lock) plugin.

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
