"""Which enemies can turn legendary, and what places the ones that always are.

    python -B people.py --snapshot <_live-plugins> --data <game Data> --out people.json.gz

Read-only. Keeps the winning NPC_ and LVLN records that name a legendary version (LTPT, LTPC) or are one,
plus every placed reference, quest, list or template that points at a record that is always legendary.
"""
import argparse, gzip, json, os, struct, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missing-assets"))
import esp

KEEP = ("EDID", "FULL", "LTPT", "LTPC", "TPLT", "TPTA", "KWDA", "SPLO", "PRKR", "ACBS", "ATKR", "PRPS")


def main():
    ap = argparse.ArgumentParser()
    for n in ("snapshot", "data", "out"):
        ap.add_argument("--" + n, required=True)
    a = ap.parse_args()
    names = esp.BASE + [l[1:] for l in esp.lines(os.path.join(a.snapshot, "plugins.txt"))
                        if l[0] == "*" and l[1:] not in esp.BASE]
    where = [(n, next((p for p in (os.path.join(a.snapshot, n), os.path.join(a.data, n)) if os.path.exists(p)), None)) for n in names]
    plugins = sorted((esp.Plugin(p, n) for n, p in where if p), key=lambda p: not p.esm)
    for p in plugins:
        if p.localized:
            esp.load_strings(p, a.data)
    name = lambda k: "%s:%06X" % k if k else None
    won, always = {}, set()
    for i, p in enumerate(plugins):
        for sig, form, flags, at, size in p.records({"NPC_", "LVLN"}):
            won[p.key(form)] = (sig, i, flags, at, size)
    people = {}
    for k, (sig, i, flags, at, size) in won.items():
        p, f = plugins[i], {}
        for s, d in esp.subs(p.data(flags, at, size)):
            if s == "LTPT" or s == "LTPC":
                f[s] = name(p.key(struct.unpack("<I", d[:4])[0]))
            elif s in KEEP:
                f.setdefault(s, p.text(d) if s == "FULL" else d.rstrip(b"\0").decode("cp1252", "replace") if s == "EDID" else
                             [name(p.key(x[0])) for x in struct.iter_unpack("<I", d[:len(d) // 4 * 4])] if s in ("KWDA", "TPTA", "TPLT", "SPLO") else d.hex())
        leg = "legendary" in (f.get("EDID", "") + f.get("FULL", "")).lower()
        if leg:
            always.add(k)
        if leg or "LTPT" in f or "LTPC" in f:
            people[name(k)] = dict(t=sig, p=i, f=f)
    always |= {tuple([x.rsplit(":", 1)[0], int(x.rsplit(":", 1)[1], 16)]) for v in people.values() for x in [v["f"].get("LTPT")] if x}
    users = {}
    for i, p in enumerate(plugins):
        pack = {struct.pack("<I", f | (n << 24)) for n, m in enumerate(p.masters + [p.name]) for o, f in always if o == m}
        if not pack:
            continue
        for top, pos, size in p.groups():
            if top not in ("CELL", "WRLD", "QUST", "NPC_", "LVLN", "FLST", "ACTI", "SCEN", "PACK"):
                continue
            for sig, form, flags, at, sz in p.walk(pos + 24, pos + size):
                if sig in ("GRUP", "NAVM", "LAND", "NAVI"):
                    continue
                raw = p.data(flags, at, sz)
                if sig in ("REFR", "ACHR"):
                    q = raw.find(b"NAME\x04\x00")
                    hit = {raw[q + 6:q + 10]} & pack if q >= 0 else ()
                else:
                    hit = {raw[j:j + 4] for j in range(len(raw) - 3)} & pack if len(raw) < 200000 else ()
                k = name(p.key(form))
                users.pop(k, None)
                if hit:
                    users[k] = [sig, i, raw[6:6 + raw[4] + 256 * raw[5]].rstrip(b"\0").decode("cp1252", "replace") if raw[:4] == b"EDID" else "",
                                flags, sorted(name(p.key(struct.unpack("<I", h)[0])) for h in hit)]
    with gzip.open(a.out, "wt", encoding="utf-8") as f:
        json.dump(dict(plugins=[p.display for p in plugins], people=people, users=users), f, separators=(",", ":"))
    print(len(people), "people and lists,", len(always), "always legendary,", len(users), "users,", os.path.getsize(a.out), "bytes")


if __name__ == "__main__":
    main()
