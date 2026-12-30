# Zone painter

Paint what goes where on a map; the generators (`../plain`) fill it. Dev only, standard library Python.

```
python serve.py <maps folder> --build python <generator> --map
```

Then open http://127.0.0.1:8770. `--build` comes last, and the map folder is appended to it.
Without it the Build button is off.

## Map folder

- `map.json`
  - `cells`: side of the square map, 1 to 11
  - `sw`: `[x, y]` of the south-west cell
  - `seed`
  - `legend`: `{"1": {"kind": "plain", "density": 1.0}, ...}`
  - `roads`: `[{"type": "paved" | "dirt", "width": units, "points": [[x, y], ...]}]`, absolute game units.
    Paved segments run north-south or east-west in steps of 1024 from the south-west corner.
  - `height`: `{"min": units, "max": units}`, only with `height.png`
- `zones.png`: 8-bit greyscale, `cells * 32 + 1` square, one pixel per LAND point (128 units), top row north.
  The value is the legend number; 0 is outside the map's shape.
- `height.png`: optional input, 16-bit greyscale, same size. `min + value / 65535 * (max - min)`.
