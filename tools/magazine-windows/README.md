# Magazine windows

Prepares magazine models for the [Magazine Windows plugin](../../f4se/plugins/ui/magazine-windows).

```
python patch.py --models <folder that holds meshes/...> --out <mod folder to write>
```

`--models` holds copies of the original models under their game paths. `--out` gets the prepared models and `F4SE/Plugins/IronMan_MagazineWindows.txt`; it is a mod folder that has to win over the gun's mod. The models belong to their authors: keep both folders out of the repository. Run it again after a gun mod changes its magazine.

For each magazine in `magazines.json` it

1. finds the rounds (each a case and a bullet, separate pieces of one shape) and splits the shape: one for each of the two
   top rounds and for each round from the first that the window shows (`window`) to the last the magazine holds (`full`),
   one for those between, and none for the rest;
2. works out where the follower goes for each number of rounds, from the line that the cases lie on;
3. adds a dark strip in the middle of the body, so that a window without rounds doesn't show what is behind the magazine.

With `"even": true` the window drains evenly from full to empty, from the round `even_from` that it shows, in place of one round a shot: any count above none shows at least one round. It adds an `even|name|first` line to the data file, which can also be added or taken out by hand.

To add a magazine, add it to `magazines.json`: its model, the names of the shapes of rounds, follower and body, what it holds, and the node of the second magazine of the reload. It needs rounds that are separate pieces, a case and a bullet each, in an unskinned shape with half precision points.

## See-through magazines

A magazine with `"type": "clear"` has a solid body in its mod. The tool makes the body a fine screen of dots (alpha test), which shows as smoked plastic, and puts inside it a shape for each round, made from the model's own, a follower, and a spring for each number of rounds. `colour` and `cover` set the plastic's colour and how dark it is. `--models` then also needs the body's material file. It writes materials and textures as well.

`python -m pytest` tests the parts that need no model.
