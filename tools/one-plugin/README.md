# One plugin

Combines our own plugins into `IronMan.esp`. The plugins stay the sources: run it again whenever one changes.

```
cd links-dump && dotnet build -c Release -o <build> && cd ..
dotnet <build>/links-dump.dll <plugin folder> links.tsv <plugin> ...
python combine.py <plugin folder> links.tsv ids.json <output>
dotnet <build>/links-dump.dll <output> merged.tsv IronMan.esp
python verify.py links.tsv merged.tsv <output>/ids.tsv <plugin folder> <output>/IronMan.esp
```

- The winner of each record is taken, as the game would today. Where an outside plugin (PRP) wins over ours, its copy is taken.
- `IronManGuns.esp`, `IronManArmor.esp` and `IronManVisuals.esp` keep their numbers. The others get a block per source from A00000. `ids.json` keeps them stable.
- `links-dump` uses Mutagen to read every link, as a check on `../gun-merge/links.py`.
- Mutagen 0.55 can't read our darkness weathers or the enemy animation races, so take those out of the copies it reads.
- `verify.py` reports `links differ` for conditions whose value is a plain number. Their bytes are unchanged.
- Test plugins are not combined. Their rooms' cells are left out.

At install, point the text lists the DLLs read at the combined plugin (keeps a `.bak` of each):

    python lists.py <ids.tsv> <list file>...

Then move the test plugins over (`<links.tsv>` must include their own links-dump):

    python relink.py <plugin folder> <links.tsv> <ids.tsv> <output folder>
