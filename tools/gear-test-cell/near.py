"""List what stands near a spot in the range, before putting something new there.

    python near.py -264 -320 "<Data>/Fallout4.esm" GearTest.esp IronManKillhouse.esp

Distances are to each object's own origin, so a large object can reach further than it shows.
"""
import math
import os
import struct
import sys

import esp
from build import ROOM

REACH = 200.0


def placed(plugin):
    """(form, base, x, y, z) for everything a plugin places in the room."""
    for sig, start, size in plugin.groups():
        if sig != "CELL":
            continue
        end = 0
        for kind, form, flags, at, length in plugin.walk(start + 24, start + size):
            if kind == "GRUP":
                if flags == 6 and plugin.key(form) == ("fallout4.esm", ROOM):
                    end = at + length
            elif kind in ("REFR", "ACHR") and at < end:
                fields = dict(esp.subs(plugin.data(flags, at, length)))
                yield (plugin.key(form), plugin.key(struct.unpack("<I", fields["NAME"])[0]),
                       *struct.unpack_from("<3f", fields["DATA"]))


def main():
    x, y = float(sys.argv[1]), float(sys.argv[2])
    for path in sys.argv[3:]:
        plugin = esp.Plugin(path, os.path.basename(path))
        found = list(placed(plugin))
        close = [f for f in found if math.dist(f[2:4], (x, y)) <= REACH]
        print(f"{plugin.display}: {len(found)} objects in the room, {len(close)} within {REACH:.0f} units")
        names = {f[1]: f"{f[1][0]} {f[1][1]:06X}" for f in close}
        for sig, form, flags, at, length in plugin.records({g[0] for g in plugin.groups()} - {"CELL", "WRLD", "QUST"}):
            if plugin.key(form) in names:
                fields = dict(esp.subs(plugin.data(flags, at, length)))
                size = struct.unpack("<6h", fields["OBND"]) if "OBND" in fields else ""
                names[plugin.key(form)] = f"{sig} {fields.get('EDID', b'')[:-1].decode('cp1252')} bounds {size}"
        for form, base, *spot in sorted(close, key=lambda f: math.dist(f[2:4], (x, y))):
            print(f"  {math.dist(spot[:2], (x, y)):4.0f}  ({spot[0]:.0f}, {spot[1]:.0f}, {spot[2]:.0f})  {names[base]}")


if __name__ == "__main__":
    main()
