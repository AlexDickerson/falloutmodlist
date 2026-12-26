# Menu Proof

A test plugin, dev only. It answers whether the game's container and vendor menus can run hidden behind a PrismaUI page, before the real screens are built. It goes once they are.

When `ContainerMenu` or `BarterMenu` opens, it hides that menu and gives the keyboard and mouse to a plain page. The page asks for commands five times a second, so it also works while the game is paused.

Write a command to `MenuProof.txt` in the F4SE log folder, or in `F4SE\AITests\copy-n` for a test copy. The file is deleted when it has been read, and answers are in `MenuProof.log`.

| Command | Does |
| --- | --- |
| `state` | Open menus, focus, mode, weights and caps |
| `list` | Both lists, with the index that `move` takes |
| `move 3 1 container` | Moves one of item 3 out of the container. `player` moves it the other way |
| `equip 3 player` | Equips or takes off |
| `takeall` | Takes everything, as the game's own button does |
| `accept`, `clear` | Closes or drops the trade |
| `close` | Closes the menu |

A file `MenuProof-plain.txt` in the same folder leaves out the guard that keeps the vendor menu open.
