"""Build IronManQuickStart.esp: a new game that starts in a test room. See README.md.

    python quickstart.py --data "<Data folder>" --skk <SKKFastStartNewGame.esp> --out ready

It starts in the gear test range. For another room, name a marker in it that is a
persistent reference, for example:

    --marker Killhouse.esp:812

If that plugin is switched off, the game starts in the range instead.
"""
import argparse
import os
import struct

import esp
from build import ROOM, field, group, header, record, zstring
from pex import CALL, CAST, JMP, JMPF, JMPT, STATIC, Name, resolve, script

NAME = "IronManQuickStart"
QUEST, MARKER, MESSAGE = 0x800, 0x801, 0x802
MQ101_DEBUG = 0x0A7D31      # 1 is the normal prologue, 2 is Bethesda's own "DO NOTHING"
SKK_QUEST = 0x001ED3
MARKER_BASE = 0x34          # XMarkerHeading
ADD, ASSIGN, EQ, LE, GT, RETURN = 0x01, 0x0D, 0x0F, 0x11, 0x12, 0x1A


def quick_script(source, marker):
    lines = {}
    for number, text in enumerate(source.splitlines(), 1):
        if text.startswith(("Event ", "Function ")):
            lines[text.split("(")[0].split()[1]] = number

    local = {"::temp0": "Bool", "::temp1": "Form", "::temp2": "ObjectReference", "::temp3": "Int",
             "::temp4": "ActorValue", "::temp5": "ActorBase", "::temp6": "Message", "::temp7": "GlobalVariable",
             "MQ101": "Quest", "other": "Quest", "player": "Actor", "count": "Int", "start": "ObjectReference",
             "here": "Cell", "there": "Cell", "::nonevar": "None"}
    flag, form, ref, number, stat, base, box, glob = (Name(f"::temp{i}") for i in range(8))
    mq101, other, player, count, start, cell, target, none, me = (Name(n) for n in (
        "MQ101", "other", "player", "count", "start", "here", "there", "::nonevar", "self"))

    def call(on, name, *args, to=none):         # `to` must match the return type
        return (CALL, [Name(name), on, to], list(args))

    def static(on, name, *args, to=none):
        return (STATIC, [Name(on), Name(name), to], list(args))

    def load(plugin, form_id, into=None):
        got = [static("Game", "GetFormFromFile", form_id, plugin, to=form)]
        return got + ([(CAST, [into, form], None)] if into else [])

    log = lambda text: call(me, "Log", text)
    wait = lambda t: static("Utility", "Wait", t)
    game, skk, own = "Fallout4.esm", "SKKFastStartNewGame.esp", NAME + ".esp"
    steps = [
        log("started"),
        *load(game, 0x01ED86, mq101), *load(game, 0x01CC2A, other),
        call(mq101, "GetStage", to=number), (GT, [flag, number, 0], None), (JMPT, [flag, "old"], None),
        call(other, "GetStage", to=number), (GT, [flag, number, 0], None), (JMPT, [flag, "old"], None),
        call(mq101, "IsCompleted", to=flag), (JMPF, [flag, "new"], None),
        "old", log("not a new game, nothing done"), (RETURN, [None], None),

        # Nothing before this move may wait: the loading screen stays up, and script time stands
        # still, until something puts the player in a cell.
        "new", static("Game", "GetPlayer", to=player),
        *load(marker[0], marker[1], start), (EQ, [flag, start, None], None), (JMPF, [flag, "go"], None),
        *load(own, MARKER, start),
        "go", call(player, "MoveTo", start, 0.0, 0.0, 0.0, True), log("moved"),
        wait(0.1), call(player, "WaitFor3DLoad", to=flag), log("loaded"),
        call(player, "GetParentCell", to=cell), call(start, "GetParentCell", to=target),
        (EQ, [flag, cell, target], None), (JMPT, [flag, "there"], None),
        log("in the wrong cell, moving again"),
        call(player, "MoveTo", start, 0.0, 0.0, 0.0, True), wait(0.1), call(player, "WaitFor3DLoad", to=flag),
        "there", (ASSIGN, [count, 0], None),
        "waiting", call(mq101, "IsRunning", to=flag), (JMPT, [flag, "running"], None),
        (LE, [flag, 20, count], None), (JMPT, [flag, "stopped"], None),
        wait(0.25), (ADD, [count, count, 1], None), (JMP, ["waiting"], None),
        "running", call(mq101, "CompleteQuest"), call(mq101, "Stop"), log("prologue stopped"),
        "stopped", static("Game", "SetInCharGen", False, False, False), static("Game", "SetCharGenHUDMode", 0),
        static("Game", "FadeOutGame", False, True, 0.0, 1.0, False),
        log("arrived"), wait(1.0),

        *load(own, MESSAGE, box), call(box, "Show", *[0.0] * 9, to=number),
        (EQ, [flag, number, 1], None), (JMPF, [flag, "special"], None),
        (CAST, [ref, player], None),
        static("GardenOfEden2", "ExecuteConsoleCommand", "sexchange", ref, to=flag), wait(2.0),
        call(player, "GetActorBase", to=base), call(base, "GetSex", to=number),
        (EQ, [flag, number, 1], None), (JMPT, [flag, "special"], None),
        log("still male"),
        static("Debug", "Notification",
               "Quick start: couldn't switch to female. Try player.sexchange in the console."),

        "special", (ASSIGN, [count, 0x2C2], None),
        "stat", (LE, [flag, count, 0x2C8], None), (JMPF, [flag, "gear"], None),
        static("Game", "GetForm", count, to=form), (CAST, [stat, form], None),
        call(player, "SetValue", stat, 5.0), (ADD, [count, count, 1], None), (JMP, ["stat"], None),

        "gear", call(player, "RemoveAllItems", None, False),
        *load(skk, 0x000F9C), call(player, "AddItem", form, 1, True),
        *load(game, 0x01EED7), call(player, "EquipItem", form, False, True),
        *load(game, 0x021B3B), call(player, "EquipItem", form, False, True),
        log("character ready"),

        *load(game, 0x38, glob), call(glob, "SetValue", 9.0),
        *load(game, 0x3A, glob), call(glob, "SetValue", 20.0),
        *load(game, 0x0D34DC, other), call(other, "SetStage", 1000, to=flag),
        *load(skk, 0x000800, other), call(other, "Start", to=flag),
        *load(game, 0x01CC2A, other), call(other, "Start", to=flag), call(other, "SetStage", 10, to=flag),
        call(other, "GetStageDone", 10, to=flag), (JMPF, [flag, "failed"], None),
        log("done, MQ102 at stage 10"), (JMP, ["end"], None),
        "failed", log("MQ102 did not reach stage 10"),
        "end",
    ]

    def function(name, params, code, names):
        code = [c if isinstance(c, str) else c + (lines[name],) for c in code]
        return (name, params, list(names.items()), resolve(code))

    return script(NAME, "Quest", [
        function("OnQuestInit", [], steps, local),
        function("Log", [("asText", "String")], [
            static("Debug", "OpenUserLog", "QuickStart", to=flag),
            static("Debug", "TraceUser", "QuickStart", Name("asText"), 0, to=flag),
        ], {"::temp0": "Bool"}),
    ], NAME + ".psc", "ironman", "ironman")


def one(plugin, kind, test):
    """The single record that passes `test`, as (form, flags, fields)."""
    found = [(form, flags, fields) for sig, form, flags, off, size in plugin.records((kind,)) if sig == kind
             for fields in [list(esp.subs(plugin.data(flags, off, size)))] if test(form, dict(fields))]
    assert len(found) == 1, f"{len(found)} {kind} records match"
    return found[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--skk", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--marker", default=f"{NAME}.esp:{MARKER:X}", metavar="PLUGIN:ID", help="where to start")
    a = ap.parse_args()

    base = esp.Plugin(os.path.join(a.data, "Fallout4.esm"), "Fallout4.esm")
    skk = esp.Plugin(a.skk, os.path.basename(a.skk))
    assert skk.masters == ["fallout4.esm"]      # so its record can be copied as it is
    masters = ["Fallout4.esm", skk.display]
    plugin, _, marker_id = a.marker.rpartition(":")
    start = (plugin, int(marker_id, 16))
    own, skk_at = 2, 1

    _, _, room = one(base, "CELL", lambda form, _: form == ROOM)
    _, _, setting = one(base, "GLOB", lambda f, _: f == MQ101_DEBUG)
    _, _, quest = one(skk, "QUST", lambda f, _: f & 0xFFFFFF == SKK_QUEST)
    globs = record(b"GLOB", MQ101_DEBUG, b"".join(
        field(k.encode(), struct.pack("<f", 2.0) if k == "FLTV" else v) for k, v in setting))
    quiet = b""
    for k, v in quest:
        if k == "DNAM":
            assert v[0] & 1
            v = bytes([v[0] & ~1]) + v[1:]          # no longer starts with the game
        quiet += field(k.encode(), v)
    name = NAME.encode()
    vmad = struct.pack("<hhHH", 6, 2, 1, len(name)) + name + struct.pack("<BH", 0, 0) + b"\3" + bytes(6)
    mine = (field(b"EDID", zstring(NAME)) + field(b"VMAD", vmad) + field(b"FULL", zstring("Quick start"))
            + field(b"DNAM", struct.pack("<HBBfI", 0x111, 0, 0, 0.0, 0)) + field(b"NEXT", b"")
            + field(b"ANAM", bytes(4)))
    quests = record(b"QUST", own << 24 | QUEST, mine) + record(b"QUST", skk_at << 24 | SKK_QUEST, quiet)
    ask = (field(b"EDID", zstring(NAME + "Sex")) + field(b"DESC", zstring("All SPECIAL stats are set to 5."))
           + field(b"FULL", zstring("Quick start")) + field(b"INAM", bytes(4)) + field(b"DNAM", struct.pack("<I", 1))
           + field(b"ITXT", zstring("Male")) + field(b"ITXT", zstring("Female")))
    messages = record(b"MESG", own << 24 | MESSAGE, ask)

    cell = b"".join(field(k.encode(), zstring("Gear Test Range") if k == "FULL" else v) for k, v in room)
    marker = record(b"REFR", own << 24 | MARKER, field(b"EDID", zstring(NAME + "Marker"))
                    + field(b"NAME", struct.pack("<I", MARKER_BASE))
                    + field(b"DATA", struct.pack("<6f", -496.0, -424.0, 0.0, 0.0, 0.0, 0.0)), 0x400)
    label = struct.pack("<I", ROOM)
    children = group(label, 6, group(label, 8, marker))         # 8 = always in memory
    block = group(struct.pack("<i", ROOM // 10 % 10), 3, record(b"CELL", ROOM, cell) + children)
    block = group(struct.pack("<i", ROOM % 10), 2, block)

    # 6 records, 4 top groups, and 4 groups around the marker
    blob = header(masters, 6 + 4 + 4, 0x803) + group(b"GLOB", 0, globs) + group(b"CELL", 0, block)
    blob += group(b"QUST", 0, quests) + group(b"MESG", 0, messages)
    os.makedirs(os.path.join(a.out, "Scripts"), exist_ok=True)
    with open(os.path.join(a.out, NAME + ".esp"), "wb") as f:
        f.write(blob)
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), NAME + ".psc")
    with open(here, encoding="utf-8") as f:
        raw = quick_script(f.read(), start)
    with open(os.path.join(a.out, "Scripts", NAME + ".pex"), "wb") as f:
        f.write(raw)
    print(NAME + ".esp", len(blob), "bytes; masters:", ", ".join(masters))


if __name__ == "__main__":
    main()
