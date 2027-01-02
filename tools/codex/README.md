# Codex data

Makes `codexdata.js`, the data behind the Codex tab of [Field Inventory](../../f4se/plugins/ui/field-inventory). Needs Python 3.10 and Node.

```
python build.py <plugins folder> <game Data folder> items.json <view folder>/codexdata.js
```

- `items.json` here says which guns, outfits and rounds get a page. To add a gun, add a line: `{"k":"plugin.esp|00ABCD","kind":"gun","n":"Name","round":"9mm Round","type":"pistol"}`, with `plugin.esp` in lower case and `type` one of the keys of `GUN_GROUPS` in `pages.py`. A round no gun had before needs `{"k":"round|Name","kind":"ammo","n":"Name"}` too.
- To make the whole file again: `python items.py <content tracker>/site/records.json <armor tiers>/outfits.csv items.json <duplicate guns>/removal.json`. Lines added by hand are lost unless records.json has them.

- The plugins folder has copies of the list's plugins and `plugins.txt`. Both folders are only read.
- `pages.py` says which enemies get a page, and which NPC stands for each variant. Every other NPC goes to a page by its template, race or faction; one that fits none has no page.
- Far Harbor and Nuka-World enemies have no pages yet.
- Entry IDs such as `gun|M4A1` are the names the content tracker uses, so its texts fit without a table in between. People write those texts, never an AI. They go into `codextext.js` next to the data, which this tool never touches.
