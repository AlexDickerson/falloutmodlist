# Archive conflicts

Lists every file that more than one mod provides, in archives and loose, who wins, and whether the copies differ.

```
python conflicts.py <MO2 folder> <profile folder> <game Data folder> <out folder> [--ini archives.txt]
```

`pairs.tsv` is the short version: who wins over whom, with how many files that really differ. `--ini` shows what changes when the named archives load from the game's INI instead of through a plugin.

It reads only the lists inside the archives, and the contents of files that several sources have. The order of archives follows the plugin order, the later one wins. That is how the game is known to work and how its loader reads (1.10.163, `0xD3F290` for the INI lists); the script doesn't ask the game.
