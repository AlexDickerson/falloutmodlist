"""Dump everything about legendary effects and unique guns from a copy of the active plugins.

    python -B survey.py --snapshot <_live-plugins> --data <game Data> --out legendary.json.gz

Read-only: reads plugins, never the mods folder. Writes one file. Two passes:
1. the winning version of every WEAP, OMOD, INNR, LVLI, LVLN, ENCH, GLOB, DFOB, AMMO, KYWD, FLST record;
2. everything else that points at a legendary effect, a marked item or a list holding one
   (placed items, containers, people, quests and their scripts, recipes).
Needs tools/missing-assets/esp.py.
"""
import argparse, collections, gzip, json, os, re, struct, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp

FULL = {"WEAP", "OMOD", "INNR", "LVLI", "LVLN", "ENCH", "GLOB", "DFOB", "AMMO", "KYWD", "FLST", "GMST"}
SKIP = {"MODL", "MODT", "MODS", "MO4T", "MO4S", "MO2T", "MO3T", "OBND", "DEST", "DSTD", "NIFZ", "NVMI"}
USERS = {"CONT", "NPC_", "QUST", "OTFT", "COBJ", "INFO", "DIAL", "ACTI", "PACK", "TERM", "PERK", "SPEL", "MGEF",
         "ARMO", "MISC", "FURN", "SCEN", "BOOK", "CELL", "WRLD", "MESG", "ALCH", "KEYM", "NOTE", "LCTN", "FACT"}
FEATURED = ("fallout4.esm", 0x1B3FAC)
MARK = re.compile(rb"legend|featured|epic|unique|customitem", re.I)


def main():
    ap = argparse.ArgumentParser()
    for n in ("snapshot", "data", "out"):
        ap.add_argument("--" + n, required=True)
    a = ap.parse_args()
    names = esp.BASE + [l[1:] for l in esp.lines(os.path.join(a.snapshot, "plugins.txt"))
                        if l[0] == "*" and l[1:] not in esp.BASE]
    plugins, missing = [], []
    for n in names:
        path = next((p for p in (os.path.join(a.snapshot, n), os.path.join(a.data, n)) if os.path.exists(p)), None)
        plugins.append(esp.Plugin(path, n)) if path else missing.append(n)
    plugins.sort(key=lambda p: not p.esm)
    for p in plugins:
        if p.localized:
            esp.load_strings(p, a.data)

    won, chain = {}, collections.defaultdict(list)
    for i, p in enumerate(plugins):
        for sig, form, flags, at, size in p.records(FULL):
            k = p.key(form)
            won[k] = (sig, i, flags, at, size)
            chain[k].append(i)
    name = lambda k: "%s:%06X" % k
    records, targets = {}, set()
    for k, (sig, i, flags, at, size) in won.items():
        p, out = plugins[i], []
        raw = p.data(flags, at, size)
        for s, d in esp.subs(raw):
            if s in SKIP:
                continue
            out.append([s, p.text(d) if s == "FULL" else
                        d.rstrip(b"\0").decode("cp1252", "replace") if s == "EDID" else d.hex()])
        ed = out[0][1] if out and out[0][0] == "EDID" else ""
        if sig == "GMST" and not MARK.search(ed.encode()):
            continue
        records[name(k)] = dict(t=sig, p=i, flags=flags, chain=chain[k], f=out)
        featured = False
        for s, d in esp.subs(raw):
            if s == "KWDA":
                featured |= any(p.key(x[0]) == FEATURED for x in struct.iter_unpack("<I", d))
        if featured or (sig in ("WEAP", "OMOD", "LVLI", "LVLN", "KYWD", "GLOB") and MARK.search(ed.encode())) \
                or (sig == "OMOD" and flags & 0x10) or (sig == "LVLI" and any(s == "LVLG" for s, _ in out)) or sig == "WEAP":
            targets.add(k)

    print("records kept", len(records), "looking for", len(targets))
    owner = collections.defaultdict(set)
    for o, f in targets:
        owner[o].add(f)
    users = {}
    for i, p in enumerate(plugins):
        ids = {f | (n << 24) for n, m in enumerate(p.masters + [p.name]) for f in owner.get(m, ())}
        if not ids:
            continue
        pack = {struct.pack("<I", x) for x in ids}
        for top, pos, size in p.groups():
            if top not in USERS:
                continue
            for sig, form, flags, at, sz in p.walk(pos + 24, pos + size):
                if sig in ("GRUP", "NAVM", "LAND", "NAVI"):
                    continue
                if sig in ("REFR", "ACHR"):
                    raw = p.data(flags, at, sz)
                    q = raw.find(b"NAME\x04\x00")
                    hit = [raw[q + 6:q + 10]] if q >= 0 and raw[q + 6:q + 10] in pack else []
                    ed = b""
                else:
                    raw = p.data(flags, at, sz)
                    hit = {raw[j:j + 4] for j in range(len(raw) - 3) if raw[j:j + 4] in pack} if len(raw) < 200000 else ()
                    ed = raw[6:6 + struct.unpack_from("<H", raw, 4)[0]] if raw[:4] == b"EDID" else b""
                k = name(p.key(form))
                if hit:
                    users[k] = [sig, i, ed.rstrip(b"\0").decode("cp1252", "replace"), flags,
                                sorted(name(p.key(struct.unpack("<I", h)[0])) for h in hit)]
                elif k in users:
                    del users[k]
    with gzip.open(a.out, "wt", encoding="utf-8") as f:
        json.dump(dict(plugins=[[p.display, p.masters, p.light] for p in plugins], missing=missing,
                       records=records, users=users), f, separators=(",", ":"))
    print(len(plugins), "plugins, missing", missing, "| users", len(users),
          collections.Counter(u[0] for u in users.values()).most_common(), "|", os.path.getsize(a.out), "bytes")


if __name__ == "__main__":
    main()
