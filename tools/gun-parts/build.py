"""Writes IronMan_GunParts.txt: the muzzle device of every muzzle part and the barrel length of every gun.

python build.py <muzzle-class.tsv> <barrel-lengths.tsv> <output file>
"""
import csv
import statistics
import sys
from collections import defaultdict

DEVICES = {"bare", "flash", "comp", "brake", "supp"}

HEADER = """# Muzzle devices and barrel lengths, made by tools/gun-parts/build.py. Don't edit it by hand.
# muzzle|plugin|form ID|bare, flash, comp, brake or supp
# gun|plugin|form ID|ammo|cm of its default barrel|cm that is usual for its ammo
# barrel|gun's plugin|gun's form ID|part's plugin|part's form ID|cm
"""


def read(path):
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def build(muzzles, lengths):
    lines = []
    devices = {}
    for row in muzzles:
        if row["class"] not in DEVICES:
            raise SystemExit(f"unknown device {row['class']!r}: {row}")
        key = row["plugin"].lower(), row["form_id"]
        # A part can be listed for several guns. A suppressor built into a barrel wins over anything else.
        if devices.get(key) != "supp":
            devices[key] = row["class"]
    lines += [f"muzzle|{plugin}|{form}|{device}" for (plugin, form), device in sorted(devices.items())]

    defaults = [row for row in lengths if not row["part_id"]]
    by_ammo = defaultdict(list)
    for row in defaults:
        by_ammo[row["ammo"]].append(float(row["cm"]))
    usual = {ammo: statistics.median(cm) for ammo, cm in by_ammo.items()}
    guns = {}
    for row in defaults:
        key = row["gun_plugin"].lower(), row["gun_id"]
        guns[key] = f"gun|{'|'.join(key)}|{row['ammo']}|{float(row['cm']):g}|{usual[row['ammo']]:g}"
    barrels = {}
    for row in lengths:
        gun = row["gun_plugin"].lower(), row["gun_id"]
        if row["part_id"] and gun in guns:
            key = gun + (row["part_plugin"].lower(), row["part_id"])
            barrels[key] = f"barrel|{'|'.join(key)}|{float(row['cm']):g}"
    lines += [line for _, line in sorted(guns.items())] + [line for _, line in sorted(barrels.items())]
    print(f"{len(devices)} muzzle parts, {len(guns)} guns, {len(barrels)} barrels")
    return lines


if __name__ == "__main__":
    muzzle_file, length_file, out = sys.argv[1:4]
    result = build(read(muzzle_file), read(length_file))
    with open(out, "w", encoding="utf-8", newline="\n") as file:
        file.write(HEADER + "\n".join(result) + "\n")
