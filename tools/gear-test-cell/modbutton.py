"""Build GearTestMods.esp: a range button that gives every loose mod for the gun in hand.

    python modbutton.py --copy "<folder with the plugin copies>" --data "<Data folder>" --out ready

See README.md. Rebuild it together with the other GearTest plugins.
"""
import argparse
import os
import struct
from collections import defaultdict

import esp
from build import MAX_MASTERS, ROOM, field, group, header, record, zstring
from pex import CALL, CAST, JMP, JMPF, JMPT, JOIN, STATIC, Name, resolve, script

NAME, SCRIPT = "GearTestMods.esp", "IronManGunMods"
# The script and saves know these by ID. The gun lists after them are free to change.
BUTTON, PLACED, GUNS, LISTS, FIRST_LIST = 0x800, 0x801, 0x802, 0x803, 0x810
PUSH_BUTTON = 0x06D13B      # the model and sound come from this base game button
SPOT = (-612.0, -320.0)     # ahead and to the left of the arrival point
ADD, ASSIGN, EQ, LT, RETURN = 0x01, 0x0D, 0x0F, 0x10, 0x1A
NOT_PLAYABLE = 4


def u32(raw, at=0):
    return struct.unpack_from("<I", raw, at)[0]


def read(plugins, data):
    """Guns, weapon mods, item names and display names, as the load order leaves them."""
    guns, mods, items = {}, {}, {}
    for p in plugins:
        if p.localized:
            esp.load_strings(p, data)
        for sig, form, flags, off, size in p.records(("WEAP", "OMOD", "MISC")):
            key = p.key(form)
            into = {"WEAP": guns, "OMOD": mods, "MISC": items}[sig]
            into.pop(key, None)
            if flags & 0x20:            # deleted
                continue
            f = {}
            for k, v in esp.subs(p.data(flags, off, size)):
                f.setdefault(k, v)
            keys = lambda s: [p.key(u32(f[s], i)) for i in range(0, len(f.get(s, b"")) // 4 * 4, 4)]
            name = p.text(f["FULL"]).strip() if "FULL" in f else ""
            if sig == "MISC":
                items[key] = name
            elif sig == "WEAP":
                if name and not flags & NOT_PLAYABLE:
                    guns[key] = (name, keys("KWDA"), keys("APPR"))
            elif f.get("DATA", b"")[10:14] == b"WEAP":
                d = f["DATA"]           # the slot it goes in at 16, then the slots it opens up
                opens = [p.key(u32(d, 24 + 4 * i)) for i in range(u32(d, 20))]
                mods[key] = (keys("MNAM"), p.key(u32(f["LNAM"])) if "LNAM" in f else None, p.key(u32(d, 16)), opens)
    return guns, mods, items


def fitting(guns, mods, items):
    """{gun: [loose mod]}. A mod fits when it shares a target keyword and its slot can be reached."""
    by_keyword = defaultdict(set)
    for key, (targets, *_) in mods.items():
        for k in targets:
            by_keyword[k].add(key)
    out = {}
    for gun, (_, keywords, slots) in guns.items():
        able = [mods[m] for m in set().union(*(by_keyword[k] for k in keywords))]
        slots, before = set(slots), -1
        while len(slots) != before:
            before = len(slots)
            for _, _, slot, opens in able:
                if slot in slots:
                    slots.update(opens)
        loose = {item for _, item, slot, _ in able if slot in slots and items.get(item)}
        if loose:
            out[gun] = sorted(loose, key=lambda i: (items[i].lower(), i))
    return out


def button_script(source):
    line = next(n for n, t in enumerate(source.splitlines(), 1) if t.startswith("Event "))
    local = {"::temp0": "Bool", "::temp1": "Form", "::temp2": "ObjectReference", "::temp3": "Int", "::temp4": "String",
             "player": "Actor", "gun": "Weapon", "index": "Int", "added": "Int", "list": "FormList",
             "::nonevar": "None"}
    flag, form, ref, number, text = (Name(f"::temp{i}") for i in range(5))
    player, gun, index, added, held, none = (Name(n) for n in ("player", "gun", "index", "added", "list", "::nonevar"))

    def call(on, name, *args, to=none):         # `to` must match the return type
        return (CALL, [Name(name), on, to], list(args))

    def static(on, name, *args, to=none):
        return (STATIC, [Name(on), Name(name), to], list(args))

    say = lambda t: static("Debug", "Notification", t)
    load = lambda i: [static("Game", "GetFormFromFile", i, NAME, to=form), (CAST, [held, form], None)]
    code = [
        static("Game", "GetPlayer", to=player), (CAST, [ref, player], None),
        (EQ, [flag, Name("akActionRef"), ref], None), (JMPF, [flag, "end"], None),
        call(player, "GetEquippedWeapon", 0, to=gun),
        (EQ, [flag, gun, None], None), (JMPF, [flag, "armed"], None), say("Equip a gun first."), (RETURN, [None], None),
        "armed", *load(GUNS), (CAST, [form, gun], None), call(held, "Find", form, to=index),
        (LT, [flag, index, 0], None), (JMPF, [flag, "found"], None),
        say("No loose mods found for this weapon."), (RETURN, [None], None),
        "found", *load(LISTS), call(held, "GetAt", index, to=form), (CAST, [held, form], None),
        say("Adding mods for this gun..."), (ASSIGN, [added, 0], None), (ASSIGN, [index, 0], None),
        "next", call(held, "GetSize", to=number), (LT, [flag, index, number], None), (JMPF, [flag, "done"], None),
        call(held, "GetAt", index, to=form), call(player, "GetItemCount", form, to=number),
        (EQ, [flag, number, 0], None), (JMPF, [flag, "skip"], None),
        call(player, "AddItem", form, 1, True), (ADD, [added, added, 1], None),
        "skip", (ADD, [index, index, 1], None), (JMP, ["next"], None),
        "done", (CAST, [text, added], None), (JOIN, [text, "Mods added: ", text], None), say(text),
        "end",
    ]
    code = resolve([c if isinstance(c, str) else c + (line,) for c in code])
    return script(SCRIPT, "ObjectReference", [("OnActivate", [("akActionRef", "ObjectReference")], list(local.items()), code)],
                  SCRIPT + ".psc", "ironman", "ironman")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--copy", required=True, help="copies of the mod plugins, with plugins.txt")
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    plugins, missing = esp.load_order(None, a.data, None, copy=a.copy)
    assert not missing, missing
    plugins = [p for p in plugins if not p.name.startswith("geartest")]
    guns, mods, items = read(plugins, a.data)
    fits = fitting(guns, mods, items)

    order = {p.name: i for i, p in enumerate(plugins)}
    display = {p.name: p.display for p in plugins}
    owners = {"fallout4.esm"} | {k[0] for k in fits} | {i[0] for loose in fits.values() for i in loose}
    masters = sorted(owners, key=order.__getitem__)
    assert len(masters) <= MAX_MASTERS, len(masters)
    at = {m: i << 24 for i, m in enumerate(masters)}
    own = len(masters) << 24
    names = sorted(fits, key=lambda g: (order[g[0]], g[1]))
    assert FIRST_LIST + len(names) <= 0xFFF

    def form_list(form, name, entries):
        return record(b"FLST", own | form, field(b"EDID", zstring(name))
                      + b"".join(field(b"LNAM", struct.pack("<I", e)) for e in entries))

    lists = form_list(GUNS, "GearTestMods_Guns", [at[o] | i for o, i in names])
    lists += form_list(LISTS, "GearTestMods_Lists", [own | FIRST_LIST + n for n in range(len(names))])
    for n, gun in enumerate(names):
        lists += form_list(FIRST_LIST + n, f"GearTestMods_{n:03}", [at[o] | i for o, i in fits[gun]])

    base = plugins[0]
    one = lambda kind, want: next(list(esp.subs(base.data(flags, off, size)))
                                  for sig, form, flags, off, size in base.records((kind,)) if sig == kind and form == want)
    look, room = dict(one("ACTI", PUSH_BUTTON)), one("CELL", ROOM)
    text = SCRIPT.encode()
    button = (field(b"EDID", zstring("GearTestMods_Button"))
              + field(b"VMAD", struct.pack("<hhHH", 6, 2, 1, len(text)) + text + struct.pack("<BH", 0, 0))
              + field(b"OBND", look["OBND"]) + field(b"FULL", zstring("Get all mods for the equipped gun"))
              + b"".join(field(k.encode(), look[k]) for k in ("MODL", "MODT", "PNAM", "FNAM")))
    # The range's own record, named as GearTest.esp names it.
    cell = b"".join(field(k.encode(), zstring("Gear Test Range") if k == "FULL" else v) for k, v in room)
    placed = record(b"REFR", own | PLACED, field(b"NAME", struct.pack("<I", own | BUTTON))
                    + field(b"DATA", struct.pack("<6f", *SPOT, 0.0, 0.0, 0.0, 0.0)))
    label = struct.pack("<I", ROOM)
    block = record(b"CELL", ROOM, cell) + group(label, 6, group(label, 9, placed))
    block = group(struct.pack("<i", ROOM % 10), 2, group(struct.pack("<i", ROOM // 10 % 10), 3, block))
    # lists, button, cell and reference; then 3 top groups and 4 around the reference
    count = len(names) + 2 + 3 + 3 + 4
    blob = (header([display[m] for m in masters], count, FIRST_LIST + len(names)) + group(b"FLST", 0, lists)
            + group(b"ACTI", 0, record(b"ACTI", own | BUTTON, button)) + group(b"CELL", 0, block))
    os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
    with open(os.path.join(a.out, NAME), "wb") as f:
        f.write(blob)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), SCRIPT + ".psc"), encoding="utf-8") as f:
        raw = button_script(f.read())
    with open(os.path.join(a.out, "Scripts", SCRIPT + ".pex"), "wb") as f:
        f.write(raw)
    verify(os.path.join(a.out, NAME), fits, count)
    print(NAME, len(names), "guns,", sum(map(len, fits.values())), "entries,", len(masters), "masters; most mods:",
          *max((len(v), guns[k][0]) for k, v in fits.items()))


def verify(path, fits, count):
    """Read the file back: right record count, and every gun leads to its own mods."""
    p = esp.Plugin(path, NAME)
    start = 24 + u32(p.buf, 4)
    assert sum(1 for _ in p.walk(start, len(p.buf))) == count == u32(p.buf, 24 + 10)
    lists = {form & 0xFFFFFF: [p.key(u32(v)) for k, v in esp.subs(p.data(flags, off, size)) if k == "LNAM"]
             for _, form, flags, off, size in p.records(("FLST",))}
    assert {g: lists[l[1]] for g, l in zip(lists[GUNS], lists[LISTS], strict=True)} == fits


if __name__ == "__main__":
    main()
