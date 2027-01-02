# Fire rates

`fire_rates.py` reads how fast each gun's automatic fire animation shoots, for `IronMan_FireRates.txt` in [Item Card Info](../../f4se/plugins/ui/item-card-info). It needs `files.py` and `esp.py` from [missing-assets](../missing-assets).

```
python -B fire_rates.py --tools <missing-assets> --mo2 <MO2 folder> --data <game Data> --out <results folder>
```

It only reads the modlist and the game, and writes four tables to `--out`: the animations with the times of their shots, the animation folders per keyword, the guns, and the gun parts that add such a keyword. Run it while the game and MO2 are closed.

`build.py <results folder> <IronMan_FireRates.txt>` then makes the table. It gives each gun the animation folder with the keywords that are most particular to it. Add gun names at the end to see how they got their number. Run both again after adding a gun mod; guns that are missing count as standard ones.
