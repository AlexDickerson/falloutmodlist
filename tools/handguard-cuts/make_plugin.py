"""Writes IronManHandguards.esp (light) from the records the profile's plugins win with.

    python -B make_plugin.py --out <mod folder>

It gives the MWII M4 a handguard slot (the gun record, with the standard handguard included), points its barrels at the
split meshes, adds a handguard per barrel, and moves the Mk 18 mod's shared "barrels", which are really handguards, to the
new slot. Its masters are only what those records refer to.
Rebuild after any plugin that changes the M4's gun or barrel records, or the shared handguards."""
import argparse
import os
import struct

import common

PLUGIN = common.OWN_PLUGIN
M4 = "mwiim4.esp"
SHARED = "ironmansharedfurniture.esp"
RAIL_SLOTS = ("ap_MWIIM4_ModRailLeft", "ap_MWIIM4_ModRailLower", "ap_MWIIM4_ModRailUpper")
# ids are saved in people's games: add at the end of a list, never reorder
KEYWORD_ID, GUARD_ID, ITEM_ID, RECIPE_ID = 0x800, 0x801, 0x820, 0x840
# key, mwiim4 barrel object id, the handguard's name
CUT = [("standard", 0x0A, "M-LOK Handguard"), ("shroud", 0xA4, "Carbine Shroud Handguard"),
       ("short", 0xA5, "Browning Firebrand Handguard"), ("trench", 0xA6, "Browning Trench Pro Handguard"),
       ("long", 0xA7, "Calico Handguard"), ("hightower", 0xA8, "Browning Hightower Handguard"),
       ("th4", 0xA9, "T-H4 Handguard"), ("torque", 0xAA, "LX-97 Torque Handguard"),
       ("ftac", 0xFE, "Colt Recon Handguard"), ("bull", 0x101, "Bull Rider Handguard")]
# key, IronManSharedFurniture object id, the handguard's name
MOVED = [("ddm4", 0xBD0, '12.5" DDM4 Handguard'), ("mlok15", 0xBD2, '15" M-LOK Handguard')]
MESH = "IronManHandguards\\mwiim4_%s_%s.nif"


def sub(t, x):
    return t.encode() + struct.pack("<H", len(x)) + x


def z(text):
    return text.encode("cp1252") + b"\0"


class Build:
    def __init__(self, order, masters):
        self.order = order
        self.masters = list(masters)
        self.groups = {}

    def index(self, name):
        low = [m.lower() for m in self.masters]
        if name not in low:
            self.masters.append(self.order.by_name[name].display)
            low.append(name)
        return low.index(name)

    def form(self, key):
        return 0 if key is None else (self.index(key[0]) << 24) | key[1]


    def move(self, p, raw):
        """4 bytes holding a form id of plugin p -> the same in ours"""
        return struct.pack("<I", self.form(p.key(struct.unpack("<I", raw)[0])))

    def moves(self, p, raw):
        return b"".join(self.move(p, raw[i:i + 4]) for i in range(0, len(raw), 4))

    def add(self, sig, form, body, flags=0):
        self.groups.setdefault(sig, []).append(sig.encode() + struct.pack("<IIIIHH", len(body), flags, form, 0, 131, 0) + body)


def data_parts(p, x):
    """OMOD DATA -> (head bytes 8..16, attach point key, slot keys, items, includes, properties)"""
    includes, nprops = struct.unpack_from("<II", x, 0)
    ap = p.key(struct.unpack_from("<I", x, 16)[0])
    n = struct.unpack_from("<I", x, 20)[0]
    slots = [p.key(v) for v in struct.unpack_from("<%dI" % n, x, 24)]
    at = 24 + 4 * n
    items = struct.unpack_from("<I", x, at)[0]
    assert items == 0 and includes == 0, "an M4 part with includes or items: not handled"
    at += 4
    props = [x[at + 24 * i:at + 24 * i + 24] for i in range(nprops)]
    assert at + 24 * nprops == len(x)
    return x[8:16], ap, slots, props


def data_bytes(b, p, head, ap, slots, props):
    out = struct.pack("<II", 0, len(props)) + head + struct.pack("<II", b.form(ap), len(slots))
    out += b"".join(struct.pack("<I", b.form(s)) for s in slots) + struct.pack("<I", 0)
    for q in props:
        if q[0] in (4, 6):              # the value is a form id
            q = q[:12] + b.move(p, q[12:16]) + q[16:]
        out += q
    return out


def gun_record(order):
    """The M4 as the gun mod has it, with what the winning record changes: (plugin to read it with, flags, subrecords).

    The winning record lists the plugins of many other guns as masters without referring to them, and would make ours
    depend on them. So the gun mod's record is the base, and only values that are not references come from the winner."""
    base, _, old = order.get((M4, 1), M4)
    win, flags, new = order.get((M4, 1))
    assert [t for t, _ in old] == [t for t, _ in new], "the winning M4 record has another layout than the gun mod's"
    out = []
    for (t, x), (_, y) in zip(old, new):
        if t == "FULL":
            out.append((t, y))
            continue
        assert len(x) == len(y), t
        z_ = bytearray(y)
        for i in range(3, len(x)):
            if x[i] != y[i]:
                a, c = (struct.unpack("<I", v[i - 3:i + 1])[0] for v in (x, y))
                if a and base.key(a) == win.key(c):       # the same record, numbered for other masters
                    z_[i - 3:i + 1] = x[i - 3:i + 1]
        # outside the stats, the winner may differ only in how references are numbered
        assert t == "DNAM" or bytes(z_) == x, f"the winning M4 record changes {t}, which this can't carry over"
        out.append((t, bytes(z_)))
    return base, flags, out


def omod(b, p, subrecords, changes, keyword, rails, drop_stats=False):
    """one attachment, moved to our masters. changes: subrecord -> new bytes"""
    body = b""
    for t, x in subrecords:
        if t == "MODT":
            continue
        if t == "DATA":
            head, ap, slots, props = data_parts(p, x)
            if drop_stats:              # a shared "barrel" that becomes a handguard: the real barrel has the numbers
                ap, slots, props = keyword, [s for s in slots if s in rails], []
            else:
                slots = [s for s in slots if s not in rails]
            x = data_bytes(b, p, head, ap, slots, props)
        elif t in ("MNAM", "FNAM"):
            x = b.moves(p, x)
        elif t == "LNAM":
            x = changes.get(t) or b.move(p, x)
        else:
            assert t in ("EDID", "FULL", "DESC", "MODL"), t
        body += sub(t, changes.get(t, x))
    return body


def item(b, p, subrecords, edid, name):
    body = b""
    for t, x in subrecords:
        if t == "EDID":
            x = z(edid)
        elif t == "FULL":
            x = z(name)
        elif t in ("PTRN", "KWDA", "YNAM", "ZNAM"):
            x = b.moves(p, x)
        else:
            assert t in ("OBND", "MODL", "MODT", "KSIZ", "DATA"), t
        body += sub(t, x)
    return body


def recipe(b, p, subrecords, edid, made):
    body = b""
    for t, x in subrecords:
        if t == "EDID":
            x = z(edid)
        elif t == "CNAM":
            x = struct.pack("<I", made)
        elif t == "FVPA":
            x = b"".join(b.move(p, x[i:i + 4]) + x[i + 4:i + 8] for i in range(0, len(x), 8))
        elif t in ("FNAM", "BNAM", "YNAM", "ZNAM"):
            x = b.moves(p, x)
        else:
            assert t in ("DESC", "INTV"), t
        body += sub(t, x)
    return body


def make(o, masters):
    b = Build(o, masters)
    mw = o.by_name[M4]
    keywords = {}
    for sig, form, flags, data in mw.records({"KYWD"}):
        keywords[dict(common.subs(data))["EDID"].rstrip(b"\0").decode()] = mw.key(form)
    rails = [keywords[n] for n in RAIL_SLOTS]

    for name in [*mw.masters, M4]:
        b.index(name)
    n_masters = len(b.masters)
    assert n_masters < 254
    new = lambda number: (n_masters << 24) | number
    slot = ("", KEYWORD_ID)
    real_form = b.form
    b.form = lambda key: new(key[1]) if key and key[0] == "" else real_form(key)

    b.add("KYWD", new(KEYWORD_ID), sub("EDID", z("ap_IM_Handguard")) + sub("FULL", z("Handguard")) + sub("TNAM", struct.pack("<I", 2)))

    barrels = {key: o.get((M4, number), M4) for key, number, _ in CUT}
    std_plugin, _, std = barrels["standard"]
    std_item_key = std_plugin.key(struct.unpack("<I", dict(std)["LNAM"])[0])
    item_plugin, _, item_record = o.get(std_item_key, M4)
    gun_name = next(x for t, x in o.get((M4, 1))[2] if t == "FULL").rstrip(b"\0").decode("cp1252")

    items = {}
    every = [(k, name) for k, _, name in CUT] + [(k, name) for k, _, name in MOVED]
    for n, (key, name) in enumerate(every):
        items[key] = new(ITEM_ID + n)
        short = name.replace("Winchester ", "")
        b.add("MISC", items[key], item(b, item_plugin, item_record, f"IM_miscmod_Handguard_{key}", f"{gun_name} {short}"))

    for n, (key, number, name) in enumerate(CUT):
        p, _, ss = barrels[key]
        won = dict(o.get((M4, number))[2])["FULL"]
        model = dict(ss)["MODL"]
        assert model.lower().startswith(b"warfightersworkshop\\mwiim4\\"), model
        # the barrel: the split mesh, the winning name, no rail slots
        b.add("OMOD", b.form((M4, number)), omod(b, p, ss, {"FULL": won, "MODL": z(MESH % ("barrel", key))}, slot, rails))
        # its handguard
        head, _, own_slots, _ = data_parts(p, dict(ss)["DATA"])
        std_head = data_parts(std_plugin, dict(std)["DATA"])[0]
        body = (sub("EDID", z(f"IM_Handguard_{key}")) + sub("FULL", z(name)) + sub("MODL", z(MESH % ("handguard", key)))
                + sub("DATA", data_bytes(b, p, std_head, slot, [s for s in own_slots if s in rails], []))
                + sub("MNAM", b.moves(std_plugin, dict(std)["MNAM"])) + sub("LNAM", struct.pack("<I", items[key])))
        b.add("OMOD", new(GUARD_ID + n), body)
        # its bench recipe: what the barrel costs
        found = None
        for k, chain in o.chain.items():
            cp, sig, _, _, data = chain[-1]
            if sig == "COBJ":
                c = dict(common.subs(data))
                if "CNAM" in c and cp.key(struct.unpack("<I", c["CNAM"])[0]) == (M4, number):
                    found = cp, list(common.subs(data))
        assert found, key
        b.add("COBJ", new(RECIPE_ID + n), recipe(b, *found, f"IM_co_Handguard_{key}", new(GUARD_ID + n)))

    for key, number, name in MOVED:
        p, _, ss = o.get((SHARED, number), SHARED)
        b.add("OMOD", b.form((SHARED, number)),
              omod(b, p, ss, {"FULL": z(name), "MODL": z(MESH % ("handguard", key)), "LNAM": struct.pack("<I", items[key])},
                   slot, rails, drop_stats=True))

    # the gun: offers the slot, and comes with the standard handguard
    gp, gflags, gun = gun_record(o)
    body, templates = b"", 0
    for t, x in gun:
        if t == "APPR":
            x += struct.pack("<I", new(KEYWORD_ID))
        elif t == "OBTS":
            templates += 1
            count, props = struct.unpack_from("<II", x)
            at = 18 + 4 * x[15]
            entries = [x[at + 7 * i:at + 7 * i + 7] for i in range(count)]
            assert at + 7 * count + 24 * props == len(x)
            entries.append(struct.pack("<IBBB", new(GUARD_ID), 0, 0, 1))
            x = struct.pack("<II", count + 1, props) + x[8:at] + b"".join(entries) + x[at + 7 * count:]
        body += sub(t, x)
    assert templates == 1, "the gun has more combinations than this handles"
    b.add("WEAP", b.form((M4, 1)), body, gflags & ~0x40000)

    return b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    o = common.Order()
    # once to see which plugins the records refer to, then again with those as masters, in load order
    needed = make(o, []).masters
    # the gun record is copied as it is, so the gun mod's own numbering comes first
    first = [*o.by_name[M4].masters, M4]
    masters = [o.by_name[n].display for n in first]
    masters += sorted((n for n in needed if n.lower() not in first), key=lambda n: o.rank[n.lower()])
    b = make(o, masters)
    assert b.masters == masters, "the masters changed between the two passes"
    total = sum(len(v) for v in b.groups.values())
    head = sub("HEDR", struct.pack("<fiI", 1.0, total + len(b.groups), 0x900)) + sub("CNAM", z("Claude"))
    head += sub("SNAM", z("Handguards of the MWII M4 as parts of their own. Needs its meshes, built by tools/handguard-cuts."))
    for m in b.masters:
        head += sub("MAST", z(m)) + sub("DATA", bytes(8))
    out = b"TES4" + struct.pack("<IIIIHH", len(head), 0x200, 0, 0, 131, 0) + head
    for sig in ("KYWD", "MISC", "WEAP", "OMOD", "COBJ"):
        records = b"".join(b.groups[sig])
        out += b"GRUP" + struct.pack("<I4sIII", 24 + len(records), sig.encode(), 0, 0, 0) + records
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, PLUGIN), "wb") as f:
        f.write(out)
    print(PLUGIN, {k: len(v) for k, v in b.groups.items()}, "masters", len(b.masters), "bytes", len(out))


if __name__ == "__main__":
    main()
