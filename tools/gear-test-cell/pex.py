"""Write IronManRangeTarget.pex without the Papyrus compiler. See the .psc.

`python pex.py --selftest "<Data folder>"` rebuilds one of Bethesda's scripts
with the same writer and compares every byte.
"""
import os
import struct
import sys

import esp

JMP, JMPT, JMPF, NOT, CALL, STATIC, CAST, JOIN = 0x14, 0x15, 0x16, 0x0A, 0x17, 0x19, 0x0E, 0x1B
FLAGS = [("hidden", 0), ("default", 2), ("mandatory", 5), ("collapsedonref", 3),
         ("collapsedonbase", 4), ("conditional", 1)]


class Name(str):
    """An identifier, as opposed to a string literal."""


def script(name, parent, functions, source, user, machine, when=0, compiled=0, const=1, hidden=False):
    """functions: [(name, params, locals, [(opcode, args, call args or None, line)], return type if any, flags if any)]

    Flags: 1 = global, 2 = native."""
    table = []

    def s(text):
        if text not in table:
            table.append(text)
        return struct.pack("<H", table.index(text))

    def value(v):
        if v is None:
            return b"\0"
        if isinstance(v, bool):
            return struct.pack("<BB", 5, v)
        if isinstance(v, int):
            return struct.pack("<Bi", 3, v)
        if isinstance(v, float):
            return struct.pack("<Bf", 4, v)
        return (b"\1" if isinstance(v, Name) else b"\2") + s(v)

    s(name), s("")
    scripted = [f for f in functions if len(f) < 6 or not f[5] & 2]
    debug = struct.pack("<BQH", 1, compiled, len(scripted))
    for fn, _, _, code, *_ in scripted:
        debug += s(name) + s("") + s(fn) + struct.pack("<BH", 0, len(code))
        debug += b"".join(struct.pack("<H", line) for *_, line in code)
    debug += struct.pack("<HH", 0, 0)
    flags = struct.pack("<H", len(FLAGS)) + b"".join(s(f) + bytes([bit]) for f, bit in FLAGS)

    body = s(parent) + s("") + struct.pack("<BI", const, hidden) + s("")
    body += struct.pack("<HHHH", 0, 0, 0, 1) + s("") + struct.pack("<H", len(functions))
    for fn, params, local, code, *returns in functions:
        body += s(fn) + s(returns[0] if returns else "None") + s("") + struct.pack("<IB", 0, returns[1] if len(returns) > 1 else 0)
        for group in (params, local):
            body += struct.pack("<H", len(group)) + b"".join(s(n) + s(t) for n, t in group)
        body += struct.pack("<H", len(code))
        for op, args, extra, _ in code:
            body += bytes([op]) + b"".join(value(v) for v in args)
            if extra is not None:
                body += value(len(extra)) + b"".join(value(v) for v in extra)
    text = lambda t: struct.pack("<H", len(t)) + t.encode("latin1")
    return (struct.pack("<IBBHQ", 0xFA57C0DE, 3, 9, 2, when) + text(source) + text(user) + text(machine)
            + struct.pack("<H", len(table)) + b"".join(map(text, table)) + debug + flags
            + struct.pack("<H", 1) + s(name) + struct.pack("<I", len(body) + 4) + body)


def resolve(code):
    """Turn jumps to labels (plain strings in the list) into relative jumps."""
    at, out = {}, []
    for item in code:
        if isinstance(item, str):
            at[item] = len(out)
        else:
            out.append(item)
    return [(op, args[:-1] + [at[args[-1]] - i], extra, line) if op in (JMP, JMPT, JMPF)
            else (op, args, extra, line) for i, (op, args, extra, line) in enumerate(out)]


def target_script():
    lines = {}
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "IronManRangeTarget.psc")
    with open(here, encoding="utf-8") as f:
        for number, text in enumerate(f, 1):
            if text.startswith(("Event ", "Function ")):
                lines[text.split("(")[0].split()[1]] = number

    me, none, flag, form, ref = (Name(n) for n in ("self", "::nonevar", "::temp0", "::temp1", "::temp2"))
    # The line of a step is the line its function starts on; only stack traces use it.
    wait = lambda t: (STATIC, [Name("utility"), Name("wait"), none], [t])
    call = lambda name, *args, to=none: (CALL, [Name(name), me, to], list(args))
    # `to` must match the return type, or the game logs an error on every call.
    unless = lambda label: (JMPF, [flag, label], None)
    when = lambda label: (JMPT, [flag, label], None)
    dead = lambda: call("IsDead", to=flag)
    log = lambda text: call("Log", text)
    timer = lambda t: call("StartTimer", t, 0)

    def function(name, params, code):
        code = [c if isinstance(c, str) else c + (lines[name],) for c in code]
        return (name, params, [("::temp0", "Bool"), ("::temp1", "Form"), ("::temp2", "ObjectReference"),
                               ("::temp3", "String"), ("::temp4", "ActorValue"), ("::nonevar", "None")], resolve(code))

    text, stat, debug = Name("::temp3"), Name("::temp4"), Name("debug")
    killer = [("akKiller", "Actor")]
    return script("IronManRangeTarget", "Actor", [
        function("OnInit", [], [log("init"), timer(3.0)]),
        function("OnLoad", [], [
            log("loaded"),
            dead(), when("timer"),
            call("Hush"), call("EnableAI", True, False),
            "timer", timer(2.0),
        ]),
        function("OnUnload", [], [log("unloaded"), call("EnableAI", True, False)]),
        function("OnCombatStateChanged", [("akTarget", "Actor"), ("aeCombatState", "Int")], [
            dead(), when("end"),
            log("combat state changed"),
            call("Hush"),
            "end",
        ]),
        function("OnDying", killer, [
            log("dying"), call("SetRestrained", False, to=flag), call("EnableAI", True, False), timer(5.0)]),
        function("OnDeath", killer, [log("died")]),
        function("OnTimer", [("aiTimerID", "Int")], [
            call("Is3DLoaded", to=flag), when("loaded"),
            log("not loaded yet"),
            (JMP, ["end"], None),
            "loaded",
            dead(), unless("freeze"),
            log("found dead"),
            call("EnableAI", True, False),
            wait(8.0),
            dead(), unless("alive"),
            log("reset"),
            call("Reset", None),
            wait(2.0),
            dead(), unless("alive"),
            log("still dead, reset while disabled"),
            call("Disable", False), call("Reset", None), call("Enable", False),
            wait(2.0),
            dead(), unless("alive"),
            log("still dead, resurrect"),
            call("Resurrect"),
            wait(2.0),
            dead(), unless("alive"),
            call("IsDisabled", to=flag), when("end"),
            log("still dead, replace"),
            call("GetBaseObject", to=form),
            call("PlaceAtMe", form, 1, False, False, False, to=ref),
            call("Disable", False), call("Delete"),
            (JMP, ["end"], None),
            "alive", log("alive again"),
            "freeze", call("Is3DLoaded", to=flag), unless("end"),
            call("Freeze"),
            timer(5.0),
            "end",
        ]),
        function("Hush", [], [
            (STATIC, [Name("game"), Name("GetForm"), form], [0x2DA]),       # SpeedMult
            (CAST, [stat, form], None),
            call("SetValue", stat, 0.0),
            call("SetRestrained", True, to=flag), call("StopCombat"),
        ]),
        function("Freeze", [], [call("Hush"), call("EnableAI", False, False)]),
        function("Log", [("asText", "String")], [
            (STATIC, [debug, Name("OpenUserLog"), flag], ["GearTest"]),
            (CAST, [text, me], None),
            (JOIN, [text, text, " "], None),
            (JOIN, [text, text, Name("asText")], None),
            (STATIC, [debug, Name("TraceUser"), flag], ["GearTest", text, 0]),
        ]),
    ], "IronManRangeTarget.psc", "ironman", "ironman")


def selftest(data):
    path = "scripts/czrulebreakerscript.pex"
    real = esp.read_ba2(os.path.join(data, "Fallout4 - Misc.ba2"), lambda n: n == path)[path]
    me, t0, t1, t2 = (Name(n) for n in ("self", "::temp0", "::temp1", "::temp2"))
    source = "Z:\\_F4\\Art\\Raw\\Scripts\\CZRuleBreakerScript.psc"
    names = real[16:16 + 2 + len(source)][2:].decode("latin1")
    ours = script("CZRuleBreakerScript", "Actor", [
        ("OnLoad", [], [("::temp0", "Bool"), ("::temp1", "Bool"), ("::temp2", "Bool")], [
            (CALL, [Name("isDead"), me, t0], [], 4),
            (NOT, [t1, t0], None, 4),
            (JMPF, [t1, 3], None, 4),
            (CALL, [Name("SetRestrained"), me, t2], [True], 5),
            (JMP, [1], None, 5),
        ])], names, "builds", "RKVBGSBUILD05",
        struct.unpack_from("<Q", real, 8)[0], real_time(real))
    return ours == real


def real_time(raw):
    """Compile time stored in a script's debug block."""
    pos = 16
    for _ in range(3):
        pos += 2 + struct.unpack_from("<H", raw, pos)[0]
    count = struct.unpack_from("<H", raw, pos)[0]
    pos += 2
    for _ in range(count):
        pos += 2 + struct.unpack_from("<H", raw, pos)[0]
    return struct.unpack_from("<Q", raw, pos + 1)[0]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        same = selftest(sys.argv[2])
        print("OK: identical to Bethesda's file" if same else "DIFFERENT from Bethesda's file")
        sys.exit(not same)
    sys.exit(__doc__)
