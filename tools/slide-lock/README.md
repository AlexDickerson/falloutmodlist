# Slide lock list

`build.py` finds the guns whose slide or bolt should stay back when they are empty, and writes `IronMan_SlideLock.txt` for the [Slide Lock](../../f4se/plugins/slide-lock) plugin.

It goes by each gun's own reload animation. If the empty reload shows the slide back from its first moments until late in the reload, the gun locks, and the place in that animation is where it locks. An AK or an MP5 reloads with the bolt closed, and an open bolt gun has it forward, so neither gets on the list.

```
python build.py <guns.tsv> <guns.json> <IronMan_SlideLock.txt> <animation folder> [...]
```

- `guns.tsv` has a line per gun with its animation folder (`gun`, `plugin`, `hip_folder`).
- `guns.json` has the form IDs (`n` name, `p` plugin, `id`, `u` for unique guns, which are left out so far).
- The animation folders hold copies of the mods' `wpnreload.hkx` files, below `_1stperson/animations`.

It prints the guns that reload with the slide closed and those without an animation in the folders. Run it again after adding or removing gun mods or changing reload animations.

`hkx.py` reads the animation files. It needs nothing but Python.
