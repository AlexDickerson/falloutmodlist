# Suits

Builds `IronManSuits.esp`: suits that stay one item, with limb sizes, paints per limb and extras as attachments. Needs [Suit Parts](../../f4se/plugins/suit-parts) in the game. A trial with five suits: leather, metal, combat, BoS Recon and IEX, each with only its own family's parts; the full list is still in [tools/outfits](../outfits), whose code this uses.

    python make.py --plugins <plugin folder> <game Data> --order <plugins.txt> --out <folder>

- `suits.py` is the table: what every version of a suit has, the limbs, sizes, paints, styles and extras.
- `white_leather.py` makes the white paint from the game's own leather. Its files stay out of this repo.
- Each limb has the class of its piece: 0 to 50 in steps of 10, from `IronManArmorTiers.esp`. The item card shows the average of the five.
- Energy and other resistances are one number for the whole suit, whatever is attached.
- Every option can be built at an armor workbench, for free. What it should cost isn't decided.
- `ids.json` ties IDs to names. Keep it, and don't rename what is in use.
- The numbers of the keywords are the same as in `f4se/shared/SuitParts.h`.
