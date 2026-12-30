"""Writes the winning copy of each gun text list, with the new Thompson added, into an output folder.

    python -I apply_lists.py <MO2 instance folder> <profile> <output folder>

Reads only. The winner of each file is the enabled mod highest in the profile's modlist.txt that holds it.
"""
import os
import sys

mo2, profile, out = sys.argv[1:4]
with open(os.path.join(mo2, "profiles", profile, "modlist.txt"), encoding="utf-8-sig") as f:
    mods = [line[1:].rstrip("\r\n") for line in f if line.startswith("+")]  # highest priority first

GUN = "M1928A1.esp|000F99"
# file -> (line to put the new ones after, the new lines). None: at the end. A prefix match is enough.
EDITS = {
    "IronMan_GunFamilies.txt": [("fallout4.esm|15B043|", [GUN + "|smg|Colt M1928A1 Thompson"])],
    "IronMan_AutomaticGuns.txt": [("Fallout4.esm|15B043|", [GUN + "|Colt M1928A1 Thompson"])],
    "IronMan_FireRates.txt": [("fallout4.esm|15B043|", ["m1928a1.esp|000F99|7.50"])],
    "IronMan_ModCredits.txt": [(None, ["M1928A1.esp|*|M1928A1 Thompson - Day of Infamy|noniac|noniac"])],
    "IronMan_GunParts.txt": [("gun|fallout4.esm|15B043|", ["gun|m1928a1.esp|000F99|Ammo45Caliber|26.7|17.9",
                                                          "muzzle|m1928a1.esp|001752|comp",
                                                          "muzzle|m1928a1.esp|00281C|supp",
                                                          "muzzle|m1928a1.esp|005600|bare"])],
}
# the old mod goes, and its credit with it
DROP = {"IronMan_ModCredits.txt": "ThompsonSMGReplacer.esp|"}

os.makedirs(os.path.join(out, "F4SE", "Plugins"), exist_ok=True)
for name, edits in EDITS.items():
    holder = next(m for m in mods if os.path.isfile(os.path.join(mo2, "mods", m, "F4SE", "Plugins", name)))
    with open(os.path.join(mo2, "mods", holder, "F4SE", "Plugins", name), "rb") as f:
        raw = f.read()
    end = b"\r\n" if b"\r\n" in raw else b"\n"
    lines = raw.split(end)
    if lines[-1] == b"":
        lines.pop()
    if name in DROP:
        lines = [x for x in lines if not x.startswith(DROP[name].encode())]
    for after, new in edits:
        add = [x.encode() for x in new if x.encode() not in lines]
        if after is None:
            at = len(lines)
        else:
            at = next((i + 1 for i, x in enumerate(lines) if x.lower().startswith(after.lower().encode())), len(lines))
        lines[at:at] = add
    with open(os.path.join(out, "F4SE", "Plugins", name), "wb") as f:
        f.write(end.join(lines) + end)
    print(f"{name}: from {holder!r}, {len(lines)} lines")
