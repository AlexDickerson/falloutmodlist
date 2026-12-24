# Recipe patch: low-res skins

`hide_low_res.py` extends `IronManRecipes.esp` (gun and armor recipe removal, built in xEdit) with 65 overrides.
Niero's CROSS mods and Handmaiden offer skins at the armor bench that are only blurry placeholders in the
Nexus files. Each override points the recipe at nothing, so the bench shouldn't list the skin. Loose pieces
that already wear one keep it.

    python3 hide_low_res.py --plugins DIR --order plugins.txt --recipes DIR/IronManRecipes.esp --out OUT

- It uses the plugin reader in `../outfits`.
- `--recipes` must be the version without these recipes (md5 9385b460...). If that patch is rebuilt, run this again on it.
- The six mods become hard masters of the patch (34 in all): rebuild before removing one.
