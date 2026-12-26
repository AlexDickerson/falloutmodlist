"""Where do given guns come from? Lists every record that names them: leveled lists, containers, people, quests, recipes, placed copies.

    python -B places.py --snapshot <plugins folder> --data <game Data> --guns guns.txt --out places.tsv

guns.txt: one "plugin.esp:00ABCD" per line. Read only. A second pass does the same for the leveled lists and form lists found in the first.
Scripts can hand out a gun by a number that isn't in any record; those aren't found."""
import argparse, collections, re, struct
import plugins as P

SKIP = re.compile(r"(?i)^(geartest|ironmanquickstart|ironmankillhouse|ironmantestkit)")
KINDS = {"WEAP", "OMOD", "NAVM", "NAVI", "LAND", "INFO", "KYWD", "STAT", "SCOL", "MSTT"}   # not a source


def scan(load, targets):
    """{(plugin, id): [target]} for the last version of every record that names a target"""
    seen, hits = set(), {}
    owners = {k[0] for k in targets}
    for p in reversed(load.plugins):
        if SKIP.match(p.name):
            continue
        order = p.masters + [p.name]
        mine = {struct.pack("<I", i << 24 | t[1]): t for i, m in enumerate(order) if m in owners for t in targets if t[0] == m}
        find = re.compile(b"|".join(map(re.escape, mine)), re.S) if mine else None
        cell = ""
        for _, pos, size in p.groups():
            for sig, form, flags, at, n in p.walk(pos + 24, pos + size):
                if sig == "GRUP" or sig in KINDS:
                    continue
                key = p.key(form)
                fresh = key not in seen
                seen.add(key)
                if sig == "CELL":
                    cell = next((d.rstrip(b"\0").decode("cp1252", "replace") for s, d in P.esp.subs(p.data(flags, at, n)) if s == "EDID"), "")
                if not fresh or not find:
                    continue
                got = {mine[m] for m in find.findall(p.data(flags, at, n))}
                if got:
                    r = P.Record(sig, p, key, flags, at, n)
                    hits[key] = (sig, r.edid or cell, p.display, "deleted" if flags & 0x20 else "starts disabled" if flags & 0x800 else "", got)
    return hits


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for n in ("snapshot", "data", "guns", "out"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--with", dest="extra", action="append", default=[])
    a = ap.parse_args()
    load = P.Load(a.snapshot, a.data, a.extra)
    targets = set()
    for l in open(a.guns, encoding="utf-8"):
        if l.strip():
            name, _, number = l.strip().rpartition(":")
            targets.add((name.lower(), int(number, 16)))
    with open(a.out, "w", encoding="utf-8") as f:
        for step in (1, 2):
            hits = scan(load, targets)
            for key, (sig, edid, plugin, state, got) in sorted(hits.items()):
                for t in sorted(got):
                    print(step, "%s:%06X" % t, sig, "%s:%06X" % key, edid, plugin, state, sep="\t", file=f)
            print("step", step, len(targets), "looked for,", len(hits), "records,", len({t for h in hits.values() for t in h[4]}), "found",
                  dict(collections.Counter(h[0] for h in hits.values())))
            targets = {k for k, h in hits.items() if h[0] in ("LVLI", "FLST")}
