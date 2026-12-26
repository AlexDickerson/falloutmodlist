# Full outfits

Builds `IronManOutfits.esp`: one-item outfits made from armor that comes in pieces, using the
models the mods and the base game already have. Also builds `GearTestOutfits.esp` (dev only), the
containers that hold them in the gear test room.

`outfits.txt` is the list of outfits. Edit it, then run:

    python build.py --plugins <plugin folder> <game Data> --order <plugins.txt> --out <folder>
    python check.py --plugins <plugin folder> <game Data> --order <plugins.txt> --files <file list> --out <folder>

`<plugin folder>` is the installer's copy of the enabled plugins, never the live mods folder.
`<file list>` has one `path<TAB>mod` per line and is optional. Base game files are not in it, so
`check.py` lists those to look at by hand.

## How an outfit works

- One armor record can show several models at once, as long as no two use the same body slot.
  Where a piece gets its paint from an attachment, the model record is copied with the paint baked in.
- Palette colors (combat armor, BoS Recon) sit on the outfit itself, as on the General's uniform.
- An outfit fills every body slot from the neck down, so no loose piece goes on top. Headgear stays separate.
- Outfits have no attachment slots, so linings and misc mods don't apply.
- Accessories that hang on attachments (IEX belt, Handmaiden straps) come along if the mod has them on by default.
- An outfit keeps the enchantment of the clothes. Scripts on pieces are dropped; most only sync paint jobs.
- `outfits.csv` in the output lists every outfit with its pieces, numbers and anything dropped.

## Gear

Some mods sell accessories (belts, radio, armband, suspenders) as attachments, one for each sex. An attachment
can't look at the wearer's sex, so a `gear` line turns the pair into one model record with a male and a female
file, painted like the piece it belongs to. Use it as `+NAME` among the pieces. It needs a body slot nothing else
in the outfit uses; 55 to 58 are free in most. It replaces the piece's own attachment on the same attach point.
Backpacks and other pieces that are armor records already just go in the piece list. They are looks only: an item
holds one enchantment, so carry weight bonuses are dropped.

`PIECE/LOOK` applies a look to one piece. Use it for the CROSS mods, where coat and clothes share an attach point.

## Armor sets

A line whose pieces hold no clothes makes an armor set ("Leather Armor Set, Heavy"). It fills only
the armor slots of its pieces (41 to 45), so it goes over anything the loose pieces go over: vault
suits, road leathers, fatigues. Clothes that fill those slots themselves, such as coats and
hazmat suits, still can't be combined with it. Loose pieces can't be added on top.

## Numbers

Armor rating = the highest tier among the pieces (0 to 50 in steps of 10). The tiers come from
`IronManArmorTiers.esp` (`tools/armor-tiers`), so build that plugin first and give `build.py` a plugin
folder and a `plugins.txt` that hold it. Damage Threshold gives the one rating to every body part.

Energy and other resistances = clothes + 40% of the chest piece + 15% of each limb (70% for a coat).
An armor set gets the weighted average of its pieces on the same scale. These are not balanced yet.

## Rules

- `ids.json` ties IDs to outfit names. Keep it, and don't rename an outfit that is in use.
- Rebuild after any update of the 36 masters, and before removing one of them.
- The CROSS mods (except Chosen of Atom and Vertibird) and Handmaiden ship most skins as low-res placeholders; the real ones are only on Gumroad. `build.py` refuses any look marked "Requires free skin pack". Alex wants only the 2K skins.
- Install both plugins together. `GearTestOutfits.esp` stays out of compiles.
- Loot lists, vendors and enemies are not touched.
