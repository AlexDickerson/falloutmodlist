# Shared attachments (IronManSharedParts.esp)

AR-pattern guns from 12 plugins use each other's sights, muzzle devices and some magazines. The plugin only adds parts and recipes. It changes no gun, receiver or existing part.

## How it works
- Every gun mod draws its parts in its own space, so a part from another mod lands in the wrong place. Our copies of the gun models (same path, so they must win in Mod Organizer) carry extra connect points: `P-IM_Rail_*` on the rail and `P-IM_Thread_*` at the end of the barrel, one for each mod that lends parts. Our copies of the shared parts, under `meshes/ironman/shared`, look for that point. Shapes stay as they are.
- `shared.py` holds what is shared with what, and the measured rail and barrel places. A sight that a gun already has isn't added again.
- `offs.py` works out the camera offsets that put the reticle where it is on the sight's own gun.
- Magazines go only between MK18.esp and Tactical ACR.esp, with those of the MSBS Grot. The other guns' reload animations expect their own magazine.
- No shared sights for the Colt 723 and the MWR M4A1, whose upper receivers don't have a free rail. The MWR M4A1 and the SR-556 take only suppressors, because their barrels end in a flash hider that can't come off.

## Rebuild
Needed after a change to one of the gun mods or their models, or to a sight, muzzle or magazine part in IronManAttachments or IronManSights.

1. Work in a folder that also has the `.py` files of `../attachment-pass`, next to `../slim` and `../str` as described there. `slim` must hold the current IronManAttachments and IronManSights.
2. Put the measuring scripts and data of the gun positions work (project files, `gun-positions/measure`) in `/tmp/m` and `/tmp/w`, and the poses in `/tmp/poses`.
3. On the PC, run `collect_models.py` with `lists/models.txt` (shapes only) and `collect_raw.py` with `lists/raw.txt` and `lists/raw2.txt` (whole files). They only read. Unpack the whole files to `/tmp/raw`. `raw2models.zip` holds the shapes of the second list, made with `shrink` from `collect_models.py`.
4. `python3 shareplug.py` writes the models and the plugin to `/tmp/mod`. `shared-ids.json` keeps form IDs the same between builds. Never delete it once the plugin has been installed.
5. `python3 shareverify.py` rereads the result and checks that every part finds its place and every reticle is on the line. `cover.py` lists receivers and barrels without our points; the three lines about the Colt 723, the SR-25's receiver and the MWR M4A1's barrel are expected.
6. `sheet.py`, `sheet2.py` and `sheet3.py 0 3` draw the fit from the side, the muzzles, and the view through the sights.
7. `python3 checklist.py` writes the game check's list and the picture series, `pack.py` packs the mod.

The models belong to the authors of the gun mods. Never put them in this repo.

## Test in the game
`game-checks/extra/shared_parts.py` fits every shared part and reloads every shared magazine. `game-checks/pictures.py --series pictures.json` takes the pictures.
