# Texture comparison

`collect_textures.py` gathers what is needed to compare how guns and their parts look: materials, texture sizes and formats, texture detail per unit of surface, and small copies of each texture. Read-only on the modlist and game folders. It uses `esp.py` and `files.py` from [missing-assets](../missing-assets); put them in the same folder:

    python -B collect_textures.py --mo2 "<MO2 folder>" --data "<game Data folder>" --list models.txt --keep pictures.txt --out <results folder>

Run it natively on the PC with no install or compile going. `models.txt` lists the models of 301 obtainable guns and every part that fits them; `pictures.txt` the ones to copy whole, for drawings.

The results hold copies of other authors' files: never commit them.
