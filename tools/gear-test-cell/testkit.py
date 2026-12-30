"""The range's test kit button, and the script that fills it for one test round.

    python testkit.py --round round.json --out ready       the script for a round
    python testkit.py --round next-round.json --check      only check the kit entries
    python testkit.py --find "M1911" --known contents.csv  look up an item's plugin and ID
    python testkit.py --button IronManKillhouse.esp --out ready    the button's plugin

See README.md. The plugin never changes between rounds; only IronManTestKit.pex does.
"""
import argparse
import csv
import json
import os
import re
import struct
import sys

import esp
from build import ROOM, field, group, header, record, zstring
from pex import CALL, CAST, JMP, JMPF, JOIN, STATIC, Name, resolve, script

NAME = "IronManTestKit"
BUTTON, PLACED = 0x800, 0x801
SPOT = (-264.0, -320.0)     # to the right of the button to the killhouse
CARRY_WEIGHT, ROOMY = 0x2DC, 5000.0
SUB, ASSIGN, EQ, LT, LE, GT, RETURN, ADD = 0x03, 0x0D, 0x0F, 0x10, 0x11, 0x12, 0x1A, 0x01
PLUGIN = re.compile(r".+\.es[pml]", re.I)


def form_id(text):
    """The ID inside its plugin, from 000F99, xx000F99, or a full ID copied from the game."""
    text = re.sub(r"^0x", "", str(text).strip(), flags=re.I)
    text = re.sub(r"^xx", "00", text, flags=re.I)
    if not re.fullmatch(r"[0-9A-Fa-f]{1,8}", text):
        raise ValueError(f"id {text!r} isn't a hex number")
    value = int(text, 16)
    value = value & 0xFFF if value >> 24 == 0xFE else value & 0xFFFFFF
    if not value:
        raise ValueError("id is 0")
    return value


def read_kit(sections):
    """[(plugin, id, count, label)] from the `kit` lists on sections and their checks.

    Two checks that need the same item share it, so the larger count wins."""
    kit, problems = {}, []
    for section in sections:
        for owner in [section] + section.get("items", []):
            where = owner.get("id") or owner.get("title")
            for entry in owner.get("kit", []):
                try:
                    plugin, count = entry["plugin"].strip(), entry.get("count", 1)
                    if not PLUGIN.fullmatch(plugin):
                        raise ValueError(f"plugin {plugin!r} isn't a plugin file name")
                    if type(count) is not int or not 0 < count <= 100000:
                        raise ValueError(f"count {count!r} isn't a whole number above 0")
                    form = form_id(entry["id"])
                except (KeyError, ValueError, AttributeError, TypeError) as e:
                    problems.append(f"{where}: {entry}: {'missing ' if isinstance(e, KeyError) else ''}{e}")
                    continue
                label = plain(entry.get("label") or f"{plugin} {form:06X}")
                key = plugin.lower(), form
                old = kit.get(key)
                kit[key] = (plugin, form, max(count, old[2]), old[3]) if old else (plugin, form, count, label)
    return list(kit.values()), problems


def plain(text):
    return str(text).encode("latin1", "replace").decode("latin1")


def kit_script(source, title, kit):
    lines = {}
    for number, text in enumerate(source.splitlines(), 1):
        found = re.match(r"(?:Event|(?:Int )?Function) (\w+)\(", text)
        if found:
            lines[found[1]] = number
    me, none, player, added, missing, got = (Name(n) for n in ("self", "::nonevar", "player", "added", "missing", "got"))
    flag, form, ref, stat, value, text = (Name(f"::temp{i}") for i in range(6))
    temps = {"::temp0": "Bool", "::temp1": "Form", "::temp2": "ObjectReference", "::temp3": "ActorValue",
             "::temp4": "Float", "::temp5": "String", "::nonevar": "None"}

    def call(on, name, *args, to=none):         # `to` must match the return type
        return (CALL, [Name(name), on, to], list(args))

    def static(on, name, *args, to=none):
        return (STATIC, [Name(on), Name(name), to], list(args))

    say = lambda t: static("Debug", "Notification", t)
    count = lambda words, number: [(CAST, [text, number], None), (JOIN, [text, words, text], None), say(text)]
    main = [
        static("Game", "GetPlayer", to=player), (CAST, [ref, player], None),
        (EQ, [flag, Name("akActionRef"), ref], None), (JMPF, [flag, "end"], None),
        say(f"Test kit: {plain(title)}" if kit else "The test kit is empty this round."),
    ]
    if kit:
        main += [
            static("Game", "GetForm", CARRY_WEIGHT, to=form), (CAST, [stat, form], None),
            call(player, "GetValue", stat, to=value), (LT, [flag, value, ROOMY], None), (JMPF, [flag, "roomy"], None),
            call(player, "ModValue", stat, ROOMY),
            "roomy", (ASSIGN, [added, 0], None), (ASSIGN, [missing, 0], None),
        ]
        for i, (plugin, item, amount, label) in enumerate(kit):
            main += [
                call(me, "Give", player, plugin, item, amount, label, to=got),
                (LT, [flag, got, 0], None), (JMPF, [flag, f"had {i}"], None),
                (ADD, [missing, missing, 1], None), (JMP, [f"next {i}"], None),
                f"had {i}", (ADD, [added, added, got], None),
                f"next {i}",
            ]
        main += [*count("Test kit ready. Items added: ", added),
                 (GT, [flag, missing, 0], None), (JMPF, [flag, "end"], None),
                 *count("Test kit: items not found: ", missing)]
    main.append("end")
    item, short = Name("item"), Name("short")
    give = [
        static("Game", "GetFormFromFile", Name("aiForm"), Name("asPlugin"), to=item),
        (EQ, [flag, item, None], None), (JMPF, [flag, "found"], None),
        (JOIN, [text, "not found: ", Name("asLabel")], None), call(me, "Log", text), (RETURN, [-1], None),
        "found", call(Name("akPlayer"), "GetItemCount", item, to=short),
        (SUB, [short, Name("aiCount"), short], None),
        (LE, [flag, short, 0], None), (JMPF, [flag, "give"], None), (RETURN, [0], None),
        "give", call(Name("akPlayer"), "AddItem", item, short, True), (RETURN, [1], None),
    ]
    log = [static("Debug", "OpenUserLog", "TestKit", to=flag),
           static("Debug", "TraceUser", "TestKit", Name("asText"), 0, to=flag)]

    def function(name, params, code, extra=(), returns="None"):
        code = [c if isinstance(c, str) else c + (lines[name],) for c in code]
        return (name, params, list(temps.items()) + list(extra), resolve(code), returns)

    return script(NAME, "ObjectReference", [
        function("OnActivate", [("akActionRef", "ObjectReference")], main,
                 [("player", "Actor"), ("added", "Int"), ("missing", "Int"), ("got", "Int")]),
        function("Give", [("akPlayer", "Actor"), ("asPlugin", "String"), ("aiForm", "Int"), ("aiCount", "Int"),
                          ("asLabel", "String")], give, [("item", "Form"), ("short", "Int")], "Int"),
        function("Log", [("asText", "String")], log),
    ], NAME + ".psc", "ironman", "ironman")


def button_plugin(killhouse):
    """The button and its place in the range. The killhouse plugin has the same button model
    and the same copy of the room, so the game's own files aren't needed."""
    p = esp.Plugin(killhouse, os.path.basename(killhouse))
    assert p.masters == ["fallout4.esm"]
    look = room = None
    for sig, form, flags, off, size in p.records(("ACTI", "CELL")):
        if sig == "ACTI" or sig == "CELL" and form == ROOM:
            fields = list(esp.subs(p.data(flags, off, size)))
            if sig == "CELL":
                room = fields
            elif dict(fields)["EDID"] == b"IronManKillhouse_RangeButton\0":
                look = dict(fields)
    own, text = 1 << 24, NAME.encode()
    button = (field(b"EDID", zstring(NAME + "_Button"))
              + field(b"VMAD", struct.pack("<hhHH", 6, 2, 1, len(text)) + text + struct.pack("<BH", 0, 0))
              + field(b"OBND", look["OBND"]) + field(b"FULL", zstring("Get the test kit for this round"))
              + b"".join(field(k.encode(), look[k]) for k in ("MODL", "MODT", "PNAM", "FNAM")))
    placed = record(b"REFR", own | PLACED, field(b"NAME", struct.pack("<I", own | BUTTON))
                    + field(b"DATA", struct.pack("<6f", *SPOT, 0.0, 0.0, 0.0, 0.0)))
    label = struct.pack("<I", ROOM)
    block = record(b"CELL", ROOM, b"".join(field(k.encode(), v) for k, v in room))
    block += group(label, 6, group(label, 9, placed))
    block = group(struct.pack("<i", ROOM % 10), 2, group(struct.pack("<i", ROOM // 10 % 10), 3, block))
    # 3 records, 2 top groups and 4 around the reference
    return (header(["Fallout4.esm"], 3 + 2 + 4, PLACED + 1)
            + group(b"ACTI", 0, record(b"ACTI", own | BUTTON, button)) + group(b"CELL", 0, block))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--round", help="a round, or the list of sections waiting for the next one")
    ap.add_argument("--check", action="store_true", help="write nothing")
    ap.add_argument("--known", help="contents.csv from build.py; items not in it are pointed out")
    ap.add_argument("--find", help="list items in --known with this in their name or editor ID")
    ap.add_argument("--button", metavar="KILLHOUSE_ESP")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = []
    if a.known:
        with open(a.known, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    if a.find:
        for hit in sorted({(r["item"], r["editor id"], r["type"], r["plugin"], r["id"]) for r in rows
                           if a.find.lower() in (r["item"] + "\n" + r["editor id"]).lower()}):
            print(*hit, sep=" | ")
        return
    if a.button:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, NAME + ".esp"), "wb") as f:
            f.write(button_plugin(a.button))
        print(NAME + ".esp written")
    if a.round:
        with open(a.round, encoding="utf-8") as f:
            data = json.load(f)
        sections, title = (data, "next round") if isinstance(data, list) else (data["sections"], data["title"])
        newgear = os.path.join(os.path.dirname(os.path.abspath(__file__)), "newgear.json")
        if os.path.exists(newgear):                     # written by coverage.py
            with open(newgear, encoding="utf-8") as f:
                sections = sections + json.load(f)
        kit, problems = read_kit(sections)
        if problems:
            sys.exit("Fix these kit entries first:\n" + "\n".join(problems))
        known = {(r["plugin"].lower(), int(r["id"], 16)) for r in rows}
        for plugin, form, count, label in kit:
            unknown = " (not in the item list)" if known and (plugin.lower(), form) not in known else ""
            print(f"{count} x {label}: {plugin} {form:06X}{unknown}")
        if not kit:
            print("no check names any items: the button will say the kit is empty")
        if not a.check:
            os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), NAME + ".psc"), encoding="utf-8") as f:
                raw = kit_script(f.read(), title, kit)
            with open(os.path.join(a.out, "Scripts", NAME + ".pex"), "wb") as f:
                f.write(raw)
            print(NAME + ".pex written for", title)


if __name__ == "__main__":
    main()
