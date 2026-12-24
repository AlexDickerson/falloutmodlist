"""Write IronManReloadOption.esp and its script. See README.md.

python build.py <output folder>
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, "gear-test-cell"))
from pex import CALL, CAST, JMPF, STATIC, Name, script  # noqa: E402

NAME = "IronManReloadOption"
SCOPES = "3dscopes.esp"
OPTION, CONTROLLER = 0x0EE1BE, 0x09029D


def build_script():
    with open(os.path.join(HERE, NAME + ".psc"), encoding="utf-8") as f:
        # The line of a step is the line its function starts on; only stack traces use it.
        lines = {text.split("(")[0].split()[1]: number for number, text in enumerate(f, 1)
                 if text.startswith(("Event ", "Function "))}

    me, none, game = Name("self"), Name("::nonevar"), Name("game")
    flag, form, player, sender = (Name("::temp%d" % i) for i in range(4))
    option, scopes = Name("option"), Name("scopes")
    call = lambda name, *args, on=me, to=none: (CALL, [Name(name), on, to], list(args))
    find = lambda form_id: (STATIC, [game, Name("GetFormFromFile"), form], [form_id, SCOPES])

    def function(name, params, local, code, event=None):
        line = lines[event or name]
        return (name, params, local + [("::nonevar", "None")],
                [step + (line,) for step in code])

    return script(NAME, "Quest", [
        function("OnQuestInit", [], [("::temp0", "Bool"), ("::temp2", "Actor"), ("::temp3", "ScriptObject")], [
            (STATIC, [game, Name("GetPlayer"), player], []),
            (CAST, [sender, player], None),
            call("RegisterForRemoteEvent", sender, "OnPlayerLoadGame", to=flag),
            call("Apply"),
            call("StartTimer", 15.0, 0),
        ]),
        function("::remote_Actor_OnPlayerLoadGame", [("akSender", "Actor")], [], [
            call("Apply"),
            call("StartTimer", 15.0, 0),
        ], event="Actor.OnPlayerLoadGame"),
        function("OnTimer", [("aiTimerID", "Int")], [], [call("Apply")]),
        function("Apply", [], [("::temp0", "Bool"), ("::temp1", "Form"), ("option", "GlobalVariable"),
                               ("scopes", "SeeThroughScopesController")], [
            find(OPTION),
            (CAST, [option, form], None),
            (CAST, [flag, option], None),
            (JMPF, [flag, 2], None),
            call("SetValue", 1.0, on=option),
            find(CONTROLLER),
            (CAST, [scopes, form], None),
            (CAST, [flag, scopes], None),
            (JMPF, [flag, 2], None),
            call("setPatchTacticalReload", True, on=scopes),
        ]),
    ], NAME + ".psc", "ironman", "ironman")


def field(sig, data):
    return sig + struct.pack("<H", len(data)) + data


def record(sig, form, flags, data):
    return sig + struct.pack("<IIIIHH", len(data), flags, form, 0, 131, 0) + data


def build_plugin():
    """One quest that starts with the game and carries the script."""
    text = lambda t: struct.pack("<H", len(t)) + t.encode("latin1")
    scripts = struct.pack("<HHH", 6, 2, 1) + text(NAME) + struct.pack("<BH", 0, 0)
    fragments = struct.pack("<BHHH", 3, 0, 0, 0)            # none, and no aliases
    quest = record(b"QUST", 0x01000800, 0, b"".join([
        field(b"EDID", NAME.encode() + b"\0"),
        field(b"VMAD", scripts + fragments),
        field(b"DNAM", struct.pack("<HBBfI", 0x11, 0, 0, 0.0, 0)),      # starts enabled
        field(b"NEXT", b""),
        field(b"ANAM", struct.pack("<I", 0)),
    ]))
    group = b"GRUP" + struct.pack("<I4siII", 24 + len(quest), b"QUST", 0, 0, 0) + quest
    header = record(b"TES4", 0, 0x200, b"".join([                       # light
        field(b"HEDR", struct.pack("<fII", 1.0, 2, 0x801)),
        field(b"CNAM", b"AlexDickerson\0"),
        field(b"MAST", b"Fallout4.esm\0"),
        field(b"DATA", bytes(8)),
    ]))
    return header + group


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(os.path.join(out, "Scripts"), exist_ok=True)
    for path, data in ((NAME + ".esp", build_plugin()), (os.path.join("Scripts", NAME + ".pex"), build_script())):
        with open(os.path.join(out, path), "wb") as f:
            f.write(data)
        print(path, len(data))
