"""Gives light machine guns to the five named characters who sit in power armor with nothing but small guns, in IronManPowerArmor.esp.

python give_lmgs.py <folder with the live plugins and plugins.txt> <game Data folder> <this repo> <new IronManPowerArmor.esp>

Copies the version of each character that wins in the load order and swaps the entry in their inventory that holds their gun. Nothing else changes.
The rest of IronManPowerArmor.esp stays as it is, byte for byte. Run it again after rebuilding that plugin or changing these characters.
"""
import os
import struct
import sys

PLUGIN = "ironmanpowerarmor.esp"
BAR, BREN = ("ironmanguns.esp", 0x015F99), ("folon_bren.esp", 0xF99)
RAIDER_GUN = ("fallout4.esm", 0x05E8E5)
# who: (the entry that holds the gun, what replaces it)
SWAP = {
    "DN054Zeke": (RAIDER_GUN, BAR),
    "DN054AtomCatPowerArmor_JohnnyD": (RAIDER_GUN, BAR),
    "DN054AtomCatPowerArmor_Duke": (RAIDER_GUN, BAR),
    "ADV015_LvlTrapperCoastBoss": (("dlccoast.esm", 0x027941), BREN),
    "DLC04OverbossColter": (("fallout4.esm", 0x0E0300), BREN),
}
ROUNDS = 90     # only for a gun that doesn't bring its own ammo to an NPC

# Which fields hold form IDs. A field in neither list stops the script.
FIRST = {"INAM", "VTCK", "TPLT", "LTPT", "LTPC", "RNAM", "SPLO", "WNAM", "ATKR", "ECOR", "PKID", "CNAM", "PNAM", "HCLF", "FTST", "ZNAM", "DOFT",
         "DPLT", "CRIF", "SNAM", "PRKR", "CNTO", "PFRN"}
EVERY = {"TPTA", "KWDA"}
PLAIN = {"EDID", "OBND", "ACBS", "COCT", "AIDT", "DATA", "DNAM", "NAM5", "NAM6", "NAM4", "MWGT", "NAM8", "QNAM", "KSIZ", "MSDK", "MSDV", "TETI",
         "TEND", "PRKZ", "SPCT", "NAM7", "MRSV", "FMRI", "FMRS", "FMIN"}

number = lambda v, at=0: struct.unpack_from("<I", v, at)[0]


def pack(fields):
    out = b""
    for sig, v in fields:
        if len(v) > 0xFFFF:
            out += b"XXXX" + struct.pack("<HI", 4, len(v)) + sig.encode() + b"\0\0" + v
        else:
            out += sig.encode() + struct.pack("<H", len(v)) + v
    return out


def convert(fields, key, text, put, old, new):
    """An NPC's fields with form IDs for the new plugin. new: the (item, count) that take the place of old."""
    fid = lambda v: v[:4] if v[:4] in (bytes(4), b"\xff" * 4) else put(key(number(v)))
    items = [(key(number(v)), v[4:]) for sig, v in fields if sig == "CNTO"]
    assert [k for k, _ in items].count(old) == 1, f"the gun to replace isn't there: {items}"
    items = [i for i in items if i[0] != old] + [(k, struct.pack("<i", n)) for k, n in new]
    items = sorted((put(k) + n for k, n in items), key=number)
    out, listed = [], False
    for sig, v in fields:
        if sig == "CNTO":
            out += [] if listed else [("CNTO", i) for i in items]
            listed = True
            continue
        if sig == "COCT":
            v = struct.pack("<I", len(items))
        elif sig in ("FULL", "SHRT"):
            assert text(v), f"no text for {sig}"
            v = text(v).encode("cp1252") + b"\0"
        elif sig == "PRPS":
            v = b"".join(fid(v[i:]) + v[i + 4:i + 8] for i in range(0, len(v), 8))
        elif sig in EVERY:
            v = b"".join(fid(v[i:]) for i in range(0, len(v), 4))
        elif sig in FIRST:
            v = fid(v) + v[4:]
        else:
            assert sig in PLAIN, f"unknown field {sig}"
        out.append((sig, v))
    return out


def add(old, records, masters, subs):
    """The plugin's bytes with these NPC records added. masters: all of them, with the new ones last."""
    size = number(old, 4)
    head = list(subs(old[24:24 + size]))
    before = sum(s == "MAST" for s, _ in head)
    at, body = 24 + size, b""
    while at < len(old):
        n = number(old, at + 4)
        group = old[at:at + n]
        if group[8:12] == b"NPC_":
            group = group[:4] + struct.pack("<I", n + len(records)) + group[8:] + records
        body += group
        at += n
    assert len(body) == len(old) - 24 - size + len(records), "the plugin has no NPC group"
    count = pos = 0
    while pos < len(body):
        count += 1
        pos += 24 if body[pos:pos + 4] == b"GRUP" else 24 + number(body, pos + 4)
    out = []
    for i, (sig, v) in enumerate(head):
        out.append((sig, v[:4] + struct.pack("<I", count) + v[8:] if sig == "HEDR" else v))
        if sig == "DATA" and sum(s == "MAST" for s, _ in head[:i + 1]) == before and head[i - 1][0] == "MAST":
            out += [x for m in masters[before:] for x in (("MAST", m.encode("cp1252") + b"\0"), ("DATA", bytes(8)))]
    head = pack(out)
    return old[:4] + struct.pack("<I", len(head)) + old[8:24] + head + body


def main(live, data, repo, dest):
    sys.path.insert(0, os.path.join(repo, "tools", "outfits"))
    import esp
    plugins, missing = esp.load_order(None, data, None, copy=live)
    assert not missing, missing
    order = [p.name for p in plugins]
    mine = plugins[order.index(PLUGIN)]
    guns = {gun for _, gun in SWAP.values()}
    won, weapons, lists = {}, {}, {}
    for p in plugins:
        for sig, form, flags, at, size in p.records(("NPC_", "WEAP", "LVLI")):
            k = p.key(form)
            if sig == "LVLI":
                lists[k] = p, flags, at, size
            elif sig == "WEAP" and k in guns:
                weapons[k] = p, list(esp.subs(p.data(flags, at, size)))
            elif sig == "NPC_":
                fields = list(esp.subs(p.data(flags, at, size)))
                name = dict(fields).get("EDID", b"").rstrip(b"\0").decode("cp1252")
                if name in SWAP:
                    won[name] = p, form, flags, p.buf[at - 8:at], fields

    def gives(k, item, seen=()):
        if k == item:
            return True
        if k not in lists or k in seen:
            return False
        p, *where = lists[k]
        return any(gives(p.key(number(v, 4)), item, (*seen, k)) for s, v in esp.subs(p.data(*where)) if s == "LVLO")

    ammo = {}
    for gun in guns:
        p, fields = weapons[gun]
        rounds = p.key(number(dict(fields)["DNAM"]))
        brings = dict(fields).get("LNAM")
        own = bool(brings) and gives(p.key(number(brings)), rounds)
        ammo[gun] = [] if own else [(rounds, ROUNDS)]
        print(f"{gun[0]}|{gun[1]:06X} fires {rounds[0]}|{rounds[1]:06X},", "and brings it to NPCs" if own else f"so it comes with {ROUNDS} rounds")

    masters = list(mine.master_names)

    def put(k):
        low = [m.lower() for m in masters]
        if k[0] not in low:
            assert order.index(k[0]) < order.index(PLUGIN), f"{k[0]} loads after {PLUGIN}"
            masters.append(plugins[order.index(k[0])].display)
            low.append(k[0])
        return struct.pack("<I", low.index(k[0]) << 24 | k[1])

    records = b""
    for name, (old, gun) in SWAP.items():
        p, form, flags, tail, fields = won[name]
        assert p.name != PLUGIN, f"{name} is in {PLUGIN} already"
        if p.localized and not p.strings:
            esp.load_strings(p, data)
        body = pack(convert(fields, p.key, p.text, put, old, [(gun, 1), *ammo[gun]]))
        records += b"NPC_" + struct.pack("<II", len(body), flags & ~0x40000) + put(p.key(form)) + tail + body
        print(f"{name} ({p.text(dict(fields)['FULL'])}), last edited by {p.name}")
    with open(dest, "wb") as f:
        f.write(add(mine.buf[:], records, masters, esp.subs))
    print("masters:", ", ".join(masters))


if __name__ == "__main__":
    main(*sys.argv[1:])
