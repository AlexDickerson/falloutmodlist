# Suits

Builds `IronManSuits.esp`: suits that stay one item, with limb sizes, paints per limb and extras as attachments. Needs [Suit Parts](../../f4se/plugins/suit-parts) in the game. A trial with six suits (leather, metal, combat, Riot, BoS Recon and IEX) ten heads (BoS Recon, Riot, Galac-Tac, three BSAA and four Gunner) and eight Gunner Collection suits and helmets, each with only its own family's parts; the full list is still in [tools/outfits](../outfits), whose code this uses.

    python make.py --plugins <plugin folder> <game Data> --order <plugins.txt> --out <folder>

- `suits.py` is the table: what every version of a suit has, the limbs, sizes, paints, styles and extras.
- `fit_body.py` rebuilds outfit meshes to the body the list uses, for mods that ship them with every BodySlide slider at zero. Its output is others' work and stays out of this repo; its usage is at the top of the file.
- `white_leather.py` makes the white paint from the game's own leather. Its files stay out of this repo.
- Each limb has the class of its piece: 0 to 50 in steps of 10, from `IronManArmorTiers.esp`. The item card shows the average of the five.
- Energy and other resistances are one number for the whole suit, whatever is attached.
- Options are changed at an armor workbench. The lightest size, paints, styles and extras are free. A medium or heavy part comes only from another suit: put a lighter one in its place there, and it becomes a loose part that fits any suit of the family. A loose part looks like that limb's armor piece on the ground.
- The plugin overrides the game's list of workbench slots (`do_ModMenuSlotKeywordList`) to put the slots in order. Rebuild it after a mod that changes that list.
- In the game a suit is called "Modular …", so that it can't be taken for a fixed outfit, which has no options at the workbench.
- The BoS Recon helmet is built the same way with no pieces of its own: helmet, eyewear and gas mask are choices, each with its own energy and radiation resistance. It takes slots 30, 47 and 49. Each helmet option brings the mesh of the mod's own goggle option, the mount that the headlamp clips onto.
- The Galac-Tac helmet has its mask, paint, headphone paint and patch as parts. The mod's HUD masks are left out: they are the same meshes with the power armor targeting display, which parts don't carry. So are its three blank custom patches.
- The BSAA helmets and headgear are meshes on an empty model, so the helmet itself is a part with one choice, and it has the armor's rating.
- The Gunner Militia headgear is built the same way. Its mod calls the helmet cover "Pants" and the balaclava "Shirt". Left out: no headgear at all, and the raised PVS-7 for goggles, which hangs in the air in front of the helmet.
- The Gunner Operator helmet, cap and gas mask are whole meshes picked by their mod's own attachments.
- The Gunner Collection suits and helmets are one mesh per configuration, with the mod's paints and decals. Its linings only change numbers, so they are not parts, and the mk II combat armor and helmet have nothing that changes their look. The Tactical armor's gloves are always on, as in the mod.
- The Ranger suits are the Veteran or Riot Gear coat with the mod's own pieces over it (plates, harness, bandoliers and pouches) as parts, and the Veteran coat its leathers. Their helmets take a mask and clear or red lenses, and the Veteran helmet a paint. Left out, as they change nothing that shows: the decals, the leathers and paint of the riot pieces, and the other lamps. What the mod's coat attachments do for boots, gloves and plating only changes numbers.
- DB-507 (Chosen of Atom), Strigidae (Courser) and Handmaiden are the CROSS mods' clothes with their coats, plates and gloves as parts. The gloves are always on, since the clothes cover the hands. Low-resolution placeholder colors, head modules and lamps that show nothing, and choices that look the same on a man are left out; suits.py says which.
- Enforcer, Turncoat and Secret Service are by limb, like the first suits: sizes and paints per piece. The second plugin's paints reach Suit Parts through overrides of the first's paint lists, which hold both plugins' entries, so both plugins must come from the same build.
- Heavy BoS is by limb, with paints and chest decals; its helmet's decals don't show and are left out. BOS Armor is its uniform, vest, plates, packs and two colors.
- A third plugin, `IronManSuits3.esp`, takes suits marked `third`, chained on the other two the same way. 2077 and Vertibird Flight are in it: CROSS clothes with a jacket and gloves, and their headset and helmet. 2077 keeps only the colors that aren't low-resolution placeholders. The PMC and Gunner Operator outfits are in it too.
- The first plugin is light and nearly full, so suits marked `second` go into `IronManSuits2.esp`, another light plugin with the first as its master. It must be enabled after `IronManSuits.esp`. The part and protection keywords stay in the first, so the F4SE plugins need no change. Its IDs are under "second" in `ids.json`.
- The IEX Expedition suit's shirt comes with every open or missing jacket (`under` in `suits.py`), so that no choice leaves the chest bare.
- The game's own by-limb sets (Raider, Synth, Robot, Marine, Trapper) and Nuka-World's (Disciples, Operators, Pack) are in the third plugin, with sizes and no paints yet. Where a size is an armor of its own, `size_armor` in `suits.py` names it.
- The USS Alpha Team (by role), the UC Operator (by vest) and the AR500 vests are there too. The Alpha Team's "Hunk" role is left out: its textures are missing. The DT Gunner pack and Desert Raven have nothing to change.
- Galac-Tac Armor: the arm guards are limbs; vest, gloves, belt, pack and shemagh are parts in a few colors, since a suit holds 32 (`painted_pieces` keeps their colors); pants and shirt are colors of the uniform.
- The PMC FAST-MT helmet takes only the top hair slot, so that long hair shows without the balaclava.
- `ids.json` ties IDs to names. Keep it, and don't rename what is in use.
- The numbers of the keywords are the same as in `f4se/shared/SuitParts.h`.
