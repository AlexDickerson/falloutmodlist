"""Turn the Papyrus compiler's assembly output (.pas) into a .pex.

Bethesda's PapyrusCompiler.exe runs under mono, its assembler doesn't, so this does the
last step. `python pasm.py in.pas out.pex`
"""
import re
import struct
import sys

OPS = {n: i for i, n in enumerate(
    "NOP IADD FADD ISUBTRACT FSUBTRACT IMULTIPLY FMULTIPLY IDIVIDE FDIVIDE IMOD NOT INEGATE FNEGATE ASSIGN CAST "
    "COMPAREEQ COMPARELT COMPARELTE COMPAREGT COMPAREGTE JUMP JUMPT JUMPF CALLMETHOD CALLPARENT CALLSTATIC RETURN "
    "STRCAT PROPGET PROPSET ARRAYCREATE ARRAYLENGTH ARRAYGETELEMENT ARRAYSETELEMENT ARRAYFINDELEMENT "
    "ARRAYRFINDELEMENT IS STRUCTCREATE STRUCTGET STRUCTSET ARRAYFINDSTRUCT ARRAYRFINDSTRUCT ARRAYADDELEMENTS "
    "ARRAYINSERTELEMENT ARRAYREMOVELASTELEMENT ARRAYREMOVEELEMENTS ARRAYCLEARELEMENTS".split())}
FIXED_ARGS = {"CALLMETHOD": 3, "CALLPARENT": 2, "CALLSTATIC": 3}    # the rest is the argument list
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def tokens(line):
    """[(is a string literal, text)], without the trailing line-number comment."""
    out = []
    for m in TOKEN.finditer(line):
        if m[2] and m[2].startswith(";"):
            break
        out.append((True, re.sub(r"\\(.)", lambda e: ESCAPES[e[1]], m[1])) if m[2] is None else (False, m[2]))
    return out


class Reader:
    def __init__(self, text):
        self.lines = [l.strip() for l in text.splitlines() if l.strip()]
        self.at = 0

    def next(self):
        self.at += 1
        return self.lines[self.at - 1]

    def block(self, end):
        """Yield (keyword, tokens) up to the closing keyword."""
        while True:
            line = self.next()
            if line == end:
                return
            t = tokens(line)
            yield t[0][1], t[1:], line


def assemble(text, machine="ironman", user="ironman", source=None, when=0):
    r, table = Reader(text), []

    def s(name):
        if name not in table:
            table.append(name)
        return struct.pack("<H", table.index(name))

    def u16(n):
        return struct.pack("<H", n)

    def value(tok):
        quoted, t = tok
        if quoted:
            return b"\2" + s(t)
        low = t.lower()
        if low == "none":
            return b"\0"
        if low in ("true", "false"):
            return bytes([5, low == "true"])
        if re.fullmatch(r"-?\d+", t):
            return struct.pack("<Bi", 3, int(t))
        if re.fullmatch(r"-?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?", t):
            return struct.pack("<Bf", 4, float(t))
        return b"\1" + s(t)

    info, flags, objects, debug, groups = {}, [], [], [], []

    def name_of(args):
        return args[0][1] if args else ""

    def function(name, state, obj, end):
        f = dict(ret="None", doc="", uf=0, fl=0, params=[], locals=[], code=[], lines=[])
        labels = {}
        for k, a, line in r.block(end):
            if k == ".userFlags": f["uf"] = int(a[0][1])
            elif k == ".docString": f["doc"] = name_of(a)
            elif k == ".return": f["ret"] = a[0][1]
            elif k in (".paramTable", ".localTable"):
                key = "params" if k == ".paramTable" else "locals"
                f[key] = [(b[0][1], b[1][1]) for _, b, _ in r.block(".end" + k[1].upper() + k[2:])]
            elif k == ".code":
                for op, b, raw in r.block(".endCode"):
                    if op.endswith(":") and not b:
                        labels[op[:-1]] = len(f["code"])
                        continue
                    f["code"].append((op, b))
                    m = re.search(r";@line (\d+)", raw)
                    f["lines"].append(int(m[1]) if m else (f["lines"] or [0])[-1])
            else:
                raise ValueError(line)
        body = s(f["ret"]) + s(f["doc"]) + struct.pack("<IB", f["uf"], f["fl"])
        for key in ("params", "locals"):
            body += u16(len(f[key])) + b"".join(s(n) + s(t) for n, t in f[key])
        body += u16(len(f["code"]))
        for i, (op, args) in enumerate(f["code"]):
            body += bytes([OPS[op]])
            if op.startswith("JUMP"):
                args = args[:-1] + [(False, str(labels[args[-1][1]] - i))]
            n = FIXED_ARGS.get(op, len(args))
            body += b"".join(value(x) for x in args[:n])
            if op in FIXED_ARGS:
                body += struct.pack("<Bi", 3, len(args) - n) + b"".join(value(x) for x in args[n:])
        debug.append((obj, state, name, 0, f["lines"]))
        return body

    while r.at < len(r.lines):
        k, *_ = tokens(r.next())
        k = k[1]
        if k == ".info":
            info = {k: name_of(a) for k, a, _ in r.block(".endInfo")}
        elif k == ".userFlagsRef":
            flags = [(a[0][1], int(a[1][1])) for _, a, _ in r.block(".endUserFlagsRef")]
        elif k == ".objectTable":
            for k, a, line in r.block(".endObjectTable"):
                obj, parent = a[0][1], a[1][1]
                const = any(t[1] == "const" for t in a[2:])
                uf, doc, auto, variables, props, states = 0, "", "", [], [], []
                for k, a, line in r.block(".endObject"):
                    if k == ".userFlags": uf = int(a[0][1])
                    elif k == ".docString": doc = name_of(a)
                    elif k == ".autoState": auto = name_of(a)
                    elif k == ".structTable":
                        assert not list(r.block(".endStructTable")), "structs are not supported"
                    elif k == ".variableTable":
                        for _, b, _ in r.block(".endVariableTable"):
                            got = {x: y for x, y, _ in r.block(".endVariable")}
                            variables.append(s(b[0][1]) + s(b[1][1]) + struct.pack("<I", int(got[".userFlags"][0][1]))
                                             + value(got[".initialValue"][0]) + bytes([any(x[1] == "const" for x in b[2:])]))
                    elif k == ".propertyTable":
                        for _, b, _ in r.block(".endPropertyTable"):
                            got = {x: y for x, y, _ in r.block(".endProperty")}
                            assert ".autoVar" in got, "only auto properties are supported"
                            props.append(s(b[0][1]) + s(b[1][1]) + s(name_of(got[".docString"]))
                                         + struct.pack("<IB", int(got[".userFlags"][0][1]), 7) + s(got[".autoVar"][0][1]))
                    elif k == ".propertyGroupTable":
                        for _, b, _ in r.block(".endPropertyGroupTable"):
                            g = [name_of(b), 0, "", []]
                            for x, y, _ in r.block(".endPropertyGroup"):
                                if x == ".userFlags": g[1] = int(y[0][1])
                                elif x == ".docString": g[2] = name_of(y)
                                elif x == ".property": g[3].append(y[0][1])
                            groups.append((obj, *g))
                    elif k == ".stateTable":
                        for _, b, _ in r.block(".endStateTable"):
                            state, fns = name_of(b), []
                            for _, c, _ in r.block(".endState"):
                                name = c[0][1]
                                fns.append(s(name) + function(name, state, obj, ".endFunction"))
                            states.append(s(state) + u16(len(fns)) + b"".join(fns))
                    else:
                        raise ValueError(line)
                body = s(parent) + s(doc) + struct.pack("<BI", const, uf) + s(auto) + u16(0)
                for part in (variables, props, states):
                    body += u16(len(part)) + b"".join(part)
                objects.append(s(obj) + struct.pack("<I", len(body) + 4) + body)

    dbg = struct.pack("<BQH", 1, when, len(debug))
    for obj, state, name, kind, lines in debug:
        dbg += s(obj) + s(state) + s(name) + struct.pack("<BH", kind, len(lines)) + b"".join(map(u16, lines))
    dbg += u16(len(groups))
    for obj, name, uf, doc, names in groups:
        dbg += s(obj) + s(name) + s(doc) + struct.pack("<IH", uf, len(names)) + b"".join(map(s, names))
    dbg += u16(0)
    uf = u16(len(flags)) + b"".join(s(n) + bytes([b]) for n, b in flags)
    text_ = lambda t: u16(len(t)) + t.encode("latin1")
    return (struct.pack("<IBBHQ", 0xFA57C0DE, 3, 9, 2, when) + text_(source or info[".source"].replace("\\", "/").split("/")[-1])
            + text_(user) + text_(machine) + u16(len(table)) + b"".join(map(text_, table)) + dbg + uf
            + u16(len(objects)) + b"".join(objects))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="latin1") as f:
        blob = assemble(f.read())
    with open(sys.argv[2], "wb") as f:
        f.write(blob)
