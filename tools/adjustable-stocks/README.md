# Adjustable stocks

Gives stocks length settings at the weapon workbench (Collapsed, Middle, Extended). Only the look changes: each new length is a copy of the
stock's weapon mod with a shifted copy of its model and the same stats, free to build. The bench page folds the lengths into one entry with
`lengths.json`, which `batch.py` writes.

The meshes are other authors' work. Neither they nor anything made from them belongs in this repository.

Run everything from a working folder outside the repository, such as `Stream Work\adjustable-stocks`, with `python -B`. The scripts read a
copy of the installed list's plugins and `loadorder.txt` (`ADJ_PLUGINS`, `../_live-plugins` if unset), models already extracted next to the
working folder, and the server's copy of the installed list (read only). They never read the live MO2 folder.

| Order | Script | Does |
| --- | --- | --- |
| 1 | `collect.py`, `survey.py` | Gathers the extracted stock models and draws them |
| 2 | `classify.py`, `dups.py` | The classes judged from those drawings (by number, so they hold for that set of models only), and stocks shipped at several lengths |
| 3 | `omods.py`, `scan2.py` | The weapon mods and recipes in the load order |
| 4 | `batch.py` | Builds the plugin, meshes and `lengths.json`. `PLAN` has each stock's travel, `COPIES` the shared copies on other guns |
| 5 | `fetch.py`, `match.py` | Reads the winning meshes from the server and finds copies of built stocks among them |
| 6 | `offers.py`, `sheets_b.py` | No length mod outside its stock's group; drawings of each length |
| 7 | `guns.py`, `server_fit.py <folder>`, `fit_sheets.py <folder>` | Fits every length on a gun on a server copy and takes side pictures |
| 8 | `sources.py`, `plugins_now.py`, `newcheck.py`, `md5remote.py` | For the handover: what the build read, and whether that changed |

`bench_stock.py` is a check for `tools/game-checks/check.py --file`: the weapon bench offers a new length and builds it.

Weapon mod ids are saved in people's games: add new stocks at the end of `PLAN` and `COPIES`, never reorder.
