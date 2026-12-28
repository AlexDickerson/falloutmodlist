# Highway

A worldspace of its own with about 3 km of divided highway, for trying vehicles. Dev only. `build.py` makes the whole plugin, without the Creation Kit: flat land along the road, hills at both sides and ends, and base game road pieces, barriers, trees and wrecks. A coupe and a motorcycle from `B21_Vehicles.esp` stand at the south end.

```
python build.py --out ready
```

In game, from the console:

```
coc IronManHighwayStart
fw 1C3473
```

`fw` sets the foggy weather, which hides how far the land goes. `coc SanctuaryExt` leads back.

It has no distant detail (LOD), navmesh or precombines, so nobody walks here and the land ends out of sight only in fog.
