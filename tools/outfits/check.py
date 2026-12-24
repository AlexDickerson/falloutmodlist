"""Check the built plugins: links, slots, names, models and materials. See README.md."""
import argparse
import gzip
import os
import struct
from collections import Counter, defaultdict

import esp
from build import BOXES, HUMAN, MAIN, PLATES, Game, material, text, u32

# Record type each link must have, for the types Game loads.
WANT = {"RNAM": None, "PTRN": None, "EITM": None, "SNDD": None, "ONAM": None, "KWDA": "KYWD", "MO2S": "MSWP",
        "MO3S": "MSWP", "MO4S": "MSWP", "MO5S": "MSWP"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugins", nargs="+", required=True)
    ap.add_argument("--order", required=True)
    ap.add_argument("--files", help="file list, one path<TAB>mod per line, .gz allowed")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    g = Game(a.plugins, a.order)
    files = set()
    if a.files:
        opener = gzip.open if a.files.endswith(".gz") else open
        with opener(a.files, "rt", encoding="utf-8", errors="replace") as f:
            files = {l.split("\t")[0].lower().replace("\\", "/") for l in f}
    bad, unknown = [], Counter()
    own = {}
    plugins = [esp.Plugin(os.path.join(a.out, n), n) for n in (MAIN, BOXES)]
    for p in plugins:
        assert p.light and len(p.masters) <= 254 and not p.localized
        for m in p.masters:
            if m not in g.order and m != MAIN.lower():
                bad.append(f"{p.display}: master {m} is not in the load order")
        for sig, form, flags, at, size in p.records(("ARMO", "ARMA", "MSWP", "CONT")):
            k = p.key(form)
            if k[0] != p.name or not 0x800 <= k[1] <= 0xFFF:
                bad.append(f"{sig} {k} is not our own light ID")
            if k in own:
                bad.append(f"{k} twice")
            own[k] = (sig, list(esp.subs(p.data(flags, at, size))), p)

    def sig_of(k):
        return own[k][0] if k in own else g.rec[k][0] if k in g.rec else None

    def link(who, k, want):
        if k is None or sig_of(k) != want:
            bad.append(f"{who}: {k} should be {want}, is {sig_of(k)}")

    def file(who, folder, name):
        path = folder + "/" + name.lower().replace("\\", "/")
        path = path.replace("meshes/meshes/", "meshes/")
        if files and name and path not in files:
            unknown[path] += 1

    names = Counter()
    for k, (sig, subs, p) in own.items():
        get = lambda s: [v for t, v in subs if t == s]
        who = f"{sig} {k[1]:03X} {text(get('EDID')[0])}"
        for s, v in subs:
            if WANT.get(s):
                for i in range(0, len(v), 4):
                    link(who, p.key(u32(v, i)), WANT[s])
            if s in ("MOD2", "MOD3", "MOD4", "MOD5"):
                file(who, "meshes", text(v))
            if s == "SNAM" and sig == "MSWP":
                file(who, "materials", material(v))
        if sig == "ARMO":
            name = text(get("FULL")[0])
            names[name] += 1
            if len(name) < 4 or not name.isprintable():
                bad.append(f"{who}: name {name!r}")
            taken = {}
            body = {i + 30 for i in range(32) if u32(get("BOD2")[0]) >> i & 1}
            for v in get("MODL"):
                m = p.key(u32(v))
                link(who, m, "ARMA")
                look = own[m][1] if m in own else g.rec[m][2]
                q = own[m][2] if m in own else g.rec[m][3]
                if HUMAN not in [q.key(u32(x)) for s, x in look if s in ("RNAM", "MODL")]:
                    bad.append(f"{who}: {m} is not for humans")
                if not any(s == "MOD3" for s, _ in look):
                    unknown[f"no female model: {name} / {text(next(x for s, x in look if s == 'EDID'))}"] += 1
                bits = u32(next(x for s, x in look if s == "BOD2"))
                for s in (i + 30 for i in range(32) if bits >> i & 1):
                    if s in taken:
                        bad.append(f"{who}: slot {s} used by {taken[s]} and {m}")
                    taken[s] = m
            if not set(taken) <= body:
                unknown[f"models use slots {sorted(set(taken) - body)} the item doesn't fill, as in the mod: {name}"] += 1
            if 33 in body:
                if 33 not in taken or not {41, 42, 43, 44, 45} <= body:
                    bad.append(f"{who}: body slots missing")
            elif not body <= PLATES or not set(taken) <= body:     # an armor set must leave the clothes alone
                bad.append(f"{who}: armor set fills {sorted(body)}, models {sorted(taken)}")
        if sig == "CONT":
            count = struct.unpack("<I", get("COCT")[0])[0]
            if count != len(get("CNTO")):
                bad.append(f"{who}: wrong item count")
            for v in get("CNTO"):
                link(who, p.key(u32(v)), "ARMO")
    bad += [f"name used twice: {n}" for n, c in names.items() if c > 1]
    held = {own[k][2].key(u32(v)) for k in own if own[k][0] == "CONT" for s, v in own[k][1] if s == "CNTO"}
    bad += [f"{k} is in no container" for k in own if own[k][0] == "ARMO" and k not in held]
    print(len(own), "records,", len(bad), "faults")
    print("\n".join(bad))
    print(len(unknown), "things to look at (files of the base game are not in the file list)")
    print("\n".join(sorted(unknown)))


if __name__ == "__main__":
    main()
