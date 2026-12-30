# Zone painter

Paint what goes where on a map; the generators (`../plain`) fill it. Dev only, standard library Python.

```
python serve.py <maps folder> --build python build.py --data <game Data folder> --template <vanilla terrain .BTR>
```

With `--install <mod folder> --slots <state.json>` (before `--build`), Install to game copies the last build there.
It refuses while a game, Mod Organizer or Wabbajack runs, or the whole PC is claimed or queued for.
It only replaces a map already installed there (master Fallout4.esm only), backs the folder up and logs it.
The first install of a new map name is done by hand. Then open http://127.0.0.1:8770. `--build` comes last, and the map folder is appended to it.
Without it the Build button is off.

## Map folder

- `map.json`
  - `name`: site id; the worldspace is `IronMan<name>`, `coc IronManSite_<name>`
  - `cells`: side of the square map, 1 to 11
  - `sw`: `[x, y]` of the south-west cell
  - `seed`
  - `legend`: `{"1": {"kind": "plain", "density": 1.0}, ...}`
    A suburb entry with `"streets": false` lays no street grid of its own.
  - `roads`: `[{"type": "paved" | "dirt", "width": units, "points": [[x, y], ...]}]`, absolute game units.
    Straight paved segments run north-south or east-west in steps of 1024 from the south-west corner.
    A paved road that does not is smoothed into a curve, forms no junctions, and through a town is its main street.
  - `height`: `{"min": units, "max": units}`, only with `height.png`
- `zones.png`: 8-bit greyscale, `cells * 32 + 1` square, one pixel per LAND point (128 units), top row north.
  The value is the legend number; 0 is outside the map's shape.
- `height.png`: optional input, 16-bit greyscale, same size. `min + value / 65535 * (max - min)`.

`build.py` writes `site/` (put `plan.json` and `terrain_hand.bin` there) and `out/` (the plugin) in the map folder.
Nothing is installed into a mod list.
