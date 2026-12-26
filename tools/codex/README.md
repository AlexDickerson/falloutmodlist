# Codex data

Makes `codexdata.js`, the data behind the Codex tab of [Field Inventory](../../f4se/plugins/field-inventory). Needs Python 3.10 and Node.

```
python items.py <content tracker>/site/records.json <armor tiers>/outfits.csv items.json
python build.py <plugins folder> <game Data folder> items.json <view folder>/codexdata.js
```

- The plugins folder has copies of the list's plugins and `plugins.txt`. Both folders are only read.
- `pages.py` says which enemies get a page, and which NPC stands for each variant. Every other NPC goes to a page by its template, race or faction; one that fits none has no page.
- Far Harbor and Nuka-World enemies have no pages yet.
- Entry IDs such as `gun|M4A1` are the names the content tracker uses, so its texts fit without a table in between. People write those texts, never an AI. They go into `codextext.js` next to the data, which this tool never touches.
