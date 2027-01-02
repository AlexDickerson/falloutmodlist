"""Compare the merged visual plugin with the plugins it replaces, field by field.

    python check.py <plugin snapshot> <profile> <survey.json> <out> <visuals.txt>

For every record of the game the winning version must be the same before and after, apart from the new numbers. Looks for
numbers that resemble a link to a merged mod but that merge.py doesn't know as one.
"""
import collections, json, struct, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "gun-merge"), str(Path(__file__).resolve().parent)]
import merge
from db import DB
from esp import Plugin

snap, prof, survey, out, listing = sys.argv[1:]
db = DB(snap, prof, survey)
sources = {l.strip().lower() for l in open(listing, encoding="utf-8") if l.strip()}
ids = {}
for line in Path(out, "ids.tsv").read_text(encoding="utf-8").splitlines()[1:]:
    a, old, new = line.split("\t")[:3]
    ids[a.lower(), int(old, 16)] = (merge.NAME.lower(), int(new, 16))
assert len(set(ids.values())) == len(ids)
new = Plugin(str(Path(out, merge.NAME)))
mine = {new.owner(r.fid): r for r in new.recs}
assert len(mine) == len(new.recs)
before = json.load(open(Path(out, "report.json")))["before"]
faults, seen = collections.defaultdict(list), set()
for key, versions in db.ver.items():
    if not any(n in sources for n, _ in versions):
        continue
    winner = db.win(key)
    if key[0] in sources:                                 # others may change a record of ours later: compare our last version
        winner = [v for v in versions if v[0] in sources][-1]
    here = mine.get(ids.get(key, key))
    if winner is None or winner[0] not in sources:
        rest = [v for v in versions if v[0] not in sources and v[0] not in db.dev]
        if not rest or rest[-1][0] != winner[0]: faults["other winner"].append(key)
        if here is not None: faults["should have been left out"].append(key)
        continue
    if here is None:
        faults["missing"].append(key); continue
    seen.add(ids.get(key, key))
    n, r = winner
    if (r.sig, r.vc, r.flags & ~0x40000) != (here.sig, here.vc, here.flags): faults["header"].append(key)
    a, b = r.fields(), here.fields()
    if [(f, len(v)) for f, v in a] != [(f, len(v)) for f, v in b]:
        faults["fields"].append(key); continue
    for (f, v), (_, w) in zip(a, b):
        for o in range(0, len(v)):
            if v[o] == w[o]: continue
            # only links may differ
            L = {x for x, q in db.field(db.p[n], r.sig.decode(), f.decode("latin1"), v)}
            if not any(x <= o < x + 4 for x in L): faults["data"].append((key, f, o))
        for x, q in db.field(db.p[n], r.sig.decode(), f.decode("latin1"), v):
            t = new.owner(struct.unpack_from("<I", w, x)[0])
            if t != ids.get(q, q): faults["link"].append((key, f, q, t))
    # numbers that look like a link into the plugin itself, outside the known places
    p = db.p[n]; own = len(p.masters)
    for f, v in a:
        L = {x for x, q in db.field(p, r.sig.decode(), f.decode("latin1"), v)}
        if f in (b"EDID", b"FULL", b"MODL", b"MODT", b"DESC"): continue
        for o in range(0, len(v) - 3):
            x = struct.unpack_from("<I", v, o)[0]
            if x >> 24 == own and own and (n, x & 0xFFFFFF) in ids and not any(abs(o - y) < 4 for y in L):
                faults["looks like a link"].append((key, r.sig, f, o))
if extra := set(mine) - seen: faults["extra"] += list(extra)
print(len(seen), "records compared;", {k: len(v) for k, v in faults.items()} or "all the same")
for k, v in faults.items(): print(k, v[:8])
sys.exit(bool(faults))
