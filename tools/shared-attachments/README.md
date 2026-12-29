# Shared attachments (IronManSharedParts.esp, IronManSharedFurniture.esp, IronManSharedPistols.esp, IronManSharedAK.esp)

AR-pattern guns from 12 plugins use each other's sights, muzzle devices and some magazines (IronManSharedParts), and stocks, pistol grips, foregrips, lasers, lights and handguards (IronManSharedFurniture). Both plugins only add parts and recipes. They change no gun, receiver or existing part, and use one set of models.

## How it works
- Every gun mod draws its parts in its own space, so a part from another mod lands in the wrong place. Our copies of the gun models (same path, so they must win in Mod Organizer) carry extra connect points: `P-IM_Rail_*` on the rail and `P-IM_Thread_*` at the end of the barrel, one for each mod that lends parts. Our copies of the shared parts, under `meshes/ironman/shared`, look for that point. Shapes stay as they are.
- `shared.py` holds what is shared with what, and the measured rail and barrel places. A sight that a gun already has isn't added again.
- `offs.py` works out the camera offsets that put the reticle where it is on the sight's own gun.
- Magazines: 30-round magazines are nearly the same size in every mod, but each gun's reload moves nodes of its own magazine model. So `magswap.py` keeps the gun's own magazine model, hides its body, and hangs the other magazine's body on the same nodes, scaled to the well by 0.92 to 1.05 and narrowed where it sits inside. The part keeps the gun's own animation keywords and reload speed. `magplan.py` says which of the gun's magazines lends its nodes for 20, 30 and 40 rounds. MK18.esp and Tactical ACR.esp share one structure, so they take each other's magazines unchanged.
- No shared drums or taped magazines, because the hands are posed around them. None for the SR-25 (.308) or the MWR M4A1, whose magazine isn't in the magazine model.
- No shared sights for the Colt 723 and the MWR M4A1, whose upper receivers don't have a free rail. The MWR M4A1 and the SR-556 take only suppressors, because their barrels end in a flash hider that can't come off.

## Furniture
- Each shared part hangs on a node `IM_Moved`, which moves it to one common origin for its kind, and looks for `P-IM_<kind>`: Stock, PGrip, FgV and FgA (foregrips), DevR, DevL and DevU (devices right, left and on top). The gun models get those points relative to their own, so parts follow each barrel. `furnplan.py` holds what is shared and the measured places.
- Base of each record: the gun's own part, for the slot, keywords, sounds and hand position. The numbers come from the shared part, kept within what the gun's own parts of that kind do. Stocks add the base game's +100% bash damage. A shared handguard keeps all numbers and slots of the gun's own barrel of about the same length, so only the looks change.
- Buffer tubes have the same diameter in every mod, so stocks fit as they are. The Mk 12's stock model also holds its pistol grip, so shared stocks hang on its bare tube.
- `guards.py` turns and moves a handguard until its top rail and receiver end line up, then places the muzzle, front sight, rail and `P-IM` points again. Shapes stay as they are.
- Left out: stocks for the Honey Badger and both ACRs (other mount) and the MWR M4A1; pistol grips where the grip is part of the receiver (MW1 M4A1, WZXM4, Honey Badger, Mk 12, MWIII ACR); angled foregrips on guns without a hand position for them (Colt 723, WZXM4, MWIII ACR); handguards on all but the Mk 18, SR-556, MW1 M4A1 and MWII M4A1, because the handguard belongs to the receiver or carries a fixed front sight. The Mk 12's 18" Heavy barrel takes no side device, and the Honey Badger takes a left one only on long barrels, both as in the original mods.

## Pistols and AKs
Two more plugins with their own models, made the same way. No model is shared with the AR build, so they can go in on their own.
- `pist.py`: 16 sights, 13 suppressors, 3 brakes, 6 lights and 5 lasers on 18 pistols. Sights hang on the slide and are lined up by their rear edge and the top of the slide, muzzle devices by the bore. 9mm suppressors stay off .45 pistols. The Desert Eagles are left out.
- `aks.py`: stocks, pistol grips, muzzle devices, sights, foregrips, lasers and magazines between the AKs of MW1Akilo47, Zenit, Aks of the wasteland, CombinedArmsNV and the Bizon. The receivers share one layout, so `REC` (middle, rear face, underside, cover) gives one shift per gun. 7.62 devices stay off the 5.45 and 9mm guns, 5.45 devices and magazines aren't shared, and handguards aren't either. The Bizon has its own top rail and no separate grip.
- `pistplug.py` and `akplug.py` write the plugins and work out the aim. `pistol-ids.json` and `ak-ids.json` keep the form IDs.

## M16 pattern guns of wzxm4.esp
Their receivers get a flat top with a rail (`flat.py`, needs `lists/raw6.txt`). The carry handle becomes the model of the Ironsights part, one A2 style handle for all four guns, so any optic takes its place. The fixed front sight stays. Their 11 own optics lose the folded front sight and move down with the rail. That takes 12 overrides in IronManSharedParts.esp, which start from the winning records, so it must load after IronManSights.

## Rebuild
Needed after a change to one of the gun mods or their models, or to a sight, muzzle or magazine part in IronManAttachments or IronManSights.

1. Work in a folder that also has the `.py` files of `../attachment-pass`, next to `../slim` and `../str` as described there. `slim` must hold the current IronManAttachments and IronManSights.
2. Put the measuring scripts and data of the gun positions work (project files, `gun-positions/measure`) in `/tmp/m` and `/tmp/w`, and the poses in `/tmp/poses`.
3. On the PC, run `collect_models.py` with `lists/models.txt` (shapes only) and `collect_raw.py` with `lists/raw.txt`, `lists/raw2.txt` and `lists/raw3.txt` (whole files). They only read. Unpack the whole files to `/tmp/raw`. `raw2models.zip` holds the shapes of the second list, made with `shrink` from `collect_models.py`.
4. `python3 shareplug.py` writes the models and the plugin to `/tmp/mod`. `shared-ids.json` keeps form IDs the same between builds. Never delete it once the plugin has been installed.
5. `python3 shareverify.py` rereads the result and checks that every part finds its place and every reticle is on the line. `cover.py` lists receivers and barrels without our points; the three lines about the Colt 723, the SR-25's receiver and the MWR M4A1's barrel are expected.
6. `sheet.py`, `sheet2.py` and `sheet3.py 0 3` draw the fit from the side, the muzzles, and the view through the sights. `sheetm.py 1` and `sheetm.py -1` draw the magazines from both sides.
7. Furniture: collect `lists/raw4.txt` too. `furn.py` lists the parts, `furnplug.py` writes both plugins and all models. `furnverify.py N 4` (N from 0 to 3) puts every part on every gun; the Mk 12's Heavy barrel is the only expected miss. `gaps.py N` (0 to 3) measures the space under grips and devices. `sheetf.py KIND`, `sheetg.py GUN` and `sheetw.py` draw the fit. `furnchecklist.py` writes the game check's list and the pictures, `furnpack.py` packs everything. Keep `furniture-ids.json` too.
8. `python3 checklist.py` writes the game check's list and the picture series, `pack.py` packs the mod.

9. Pistols and AKs: collect `lists/raw5.txt`. `pist.py`, then `pistplug.py`; `aks.py`, then `akplug.py`. `pistverify.py HOSTS` and `akverify.py HOSTS` put a part of each kind on every barrel, slide, handguard and receiver, `akeye.py N 3` checks the aim from the finished plugin, `pistsheet.py` and `aksheet.py` draw the fit. `pairchecklist.py pistols` and `ak` write the game check's lists and the pictures, `pairpack.py` packs both.

10. After a change to a barrel or muzzle device: `gapar.py N` (0 to 3) and `gaps2.py` measure the space between barrel and device, `gapall.py 1` and `2` do AKs and pistols. The MCW's integral suppressor barrel is a false alarm. `m16pics.py 510` draws the view through the M16's optics, `overcheck.py` compares our overrides with the winners, `dup.py PLUGIN` counts names listed twice on a pistol, `fixpack.py OLD OUT` packs only the models that changed.

11. The other guns (rifles, shotguns, SMGs outside the AR, pistol and AK sets): run after steps 1 to 9, because they reuse those sets' parts. Collect `lists/raw8.txt`. `othhosts.py` names the guns, `othrail.py` and `othanch.py` hold where each rail is, `othmuz.py` where each barrel ends, `othgrip.py` the lower rails. `oth.py` writes the models, then `othplug.py` the plugin. `othverify.py N 4` (0 to 3) puts a part of each kind on every barrel and receiver; the CWMP5's Task Force barrel is 0.9 short, as with its own devices. `othpic.py N 3` and `othsheet.py` draw the views and the fit. `othchecklist.py` and `othpack.py` finish it. Keep `others-ids.json`.

12. `python3 nifcheck.py FOLDER` on every finished build, before packing. It finds shaders that point at a wrong block, which crash the game (three US Palm magazines did).

Delete `db.pkl` after replacing a plugin in `slim`. It is a cache, and an old one gives an old build without a warning.

The models belong to the authors of the gun mods. Never put them in this repo.

## Test in the game
`game-checks/extra/shared_parts.py` fits every shared part and reloads every shared magazine. `SHARED_LIST=furniture`, `parts`, `pistols`, `ak` or `others` runs one list. `game-checks/pictures.py --series` with `pictures.json`, `furniture-pictures.json`, `pistols-pictures.json`, `ak-pictures.json` or `others-pictures.json` takes the pictures, `scopes-pictures.json` those of the long scopes. `fixes-pictures.json` holds the M16 flat tops and the handguards whose barrels stopped short.
