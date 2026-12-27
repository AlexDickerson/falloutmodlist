"""Rereads IronManNoLegendaries.esp and compares it, field by field, with the versions that win without it.

    python -B check.py --snapshot <_live-plugins> --data <game Data> --plugin <IronManNoLegendaries.esp> [--with <new plugin> ...]

Reads form IDs with its own decoder: a copied field must name the same records as before. Exit code 1 if anything else differs.
"""
import argparse, collections, re, struct, sys

import plugins as P
from build import CARRIED
from plugins import WEAPON as W, ARMOR as A, FEATURED, esp, prop, u32

ME = "ironmannolegendaries.esp"
FLAG = 0x10
ALLOWED = {"OMOD": {"DATA", "DESC"}, "GLOB": {"FLTV"}, "GMST": {"DATA"}, "LVLN": {"LVLD", "LLCT", "LVLO", "LLKC", "COED", "LVLG"},
           "NPC_": {"CNTO", "FULL", "KSIZ", "KWDA", "SPCT", "SPLO"}, "WEAP": {"KSIZ", "KWDA"}}


def same(old, new, a, b, kind, field):
    """True if bytes b in the new record say what a said in the old one, form IDs included"""
    if field in ("FULL", "SHRT", "DESC"):
        return True   # compared as text by the caller
    if len(a) != len(b):
        return False
    i, moved = 0, 0
    while i < len(a):
        if a[i] == b[i]:
            i += 1
            continue
        if i < 3 or old.ref(a[i - 3:i + 1]) != new.ref(b[i - 3:i + 1]):   # only the top byte of a form ID may change
            return False
        moved += 1
        i += 1
    if P.KINDS.get(kind, {}).get(field) == "many" or P.KINDS.get(kind, {}).get(field) == "one":
        n = len(a) // 4 if P.KINDS[kind][field] == "many" else 1
        return all((u32(a, 4 * j) == u32(b, 4 * j) == 0) or old.ref(a[4 * j:4 * j + 4]) == new.ref(b[4 * j:4 * j + 4]) for j in range(n))
    return True


def main():
    ap = argparse.ArgumentParser()
    for n in ("snapshot", "data", "plugin"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--with", dest="extra", action="append", default=[])
    a = ap.parse_args()
    load = P.Load(a.snapshot, a.data, a.extra)
    load.plugins = [p for p in load.plugins if p.name != ME and not p.name.startswith("ironmangunnames")]
    load.rank = {p.name: i for i, p in enumerate(load.plugins)}
    kinds = set(ALLOWED) | {"KYWD", "ENCH", "SPEL"}
    won = load.winners(kinds)
    mine = esp.Plugin(a.plugin, "IronManNoLegendaries.esp")
    bad, count = [], collections.Counter()
    problem = lambda r, *x: bad.append((r.sig, "%s:%06X" % r.key, r.edid) + x)
    if [load.rank.get(m, -1) for m in mine.masters] != sorted(load.rank.get(m, -1) for m in mine.masters) or -1 in [load.rank.get(m, -1) for m in mine.masters]:
        bad.append(("masters missing or out of order",))
    if mine.flags != 0x200:
        bad.append(("flags", hex(mine.flags)))
    after = dict(won)
    names = {k: r.edid for k, r in won.items() if r.sig in ("KYWD", "ENCH", "SPEL", "OMOD")}
    for sig, pos, size in mine.groups():
        for kind, form, flags, at, n in mine.walk(pos + 24, pos + size):
            r = P.Record(kind, mine, mine.key(form), flags, at, n)
            old = won.get(r.key)
            count[kind] += 1
            if old is None or old.sig != kind:
                problem(r, "no such record in the list")
                continue
            after[r.key] = r
            allowed = ALLOWED[kind]
            f = [(s, d) for s, d in old.fields if s not in allowed]
            g = [(s, d) for s, d in r.fields if s not in allowed]
            if [s for s, _ in f] != [s for s, _ in g]:
                problem(r, "fields", [s for s, _ in f], [s for s, _ in g])
                continue
            for (s, x), (_, y) in zip(f, g):
                if s in ("FULL", "SHRT", "DESC"):
                    if load.text(old.plugin, x, s) != y.rstrip(b"\0").decode("cp1252"):
                        problem(r, s, load.text(old.plugin, x, s), y)
                elif not same(old, r, x, y, kind, s):
                    problem(r, s, x[:40].hex(), y[:40].hex())
            change = (old.flags ^ flags) & ~0x40000
            if change & ~(FLAG if kind == "OMOD" else 0x40 if kind == "GLOB" else 0):
                problem(r, "record flags", hex(old.flags), hex(flags))
            if kind == "OMOD":
                m, o = P.Mod(r), P.Mod(old)
                refs = lambda rec, mod, d: [rec.ref(d[24 + 4 * i:28 + 4 * i]) for i in range(mod.slots)] + \
                    [rec.ref(d[mod.head_end + 7 * j:][:4]) for j in range(mod.count)]
                plain = lambda rec, xs: [(x[:12], rec.ref(x[12:16]) if x[0] in (4, 6) and u32(x, 12) else x[12:16], x[16:]) for x in xs]
                left, right = plain(old, o.props), plain(r, m.props)
                rest = iter(left)
                if not all(x in rest for x in right):
                    problem(r, "a property that wasn't there, or in another order")
                if m.point != o.point or m.form != o.form or refs(r, m, r.get("DATA")) != refs(old, o, old.get("DATA")):
                    problem(r, "slot or included parts")
                text = load.text(old.plugin, old.get("DESC") or b"\0", "DESC") if old.get("DESC") else ""
                mytext = (r.get("DESC") or b"").rstrip(b"\0").decode("cp1252")
                source = iter(re.findall(r"\w+", text))
                if not all(t in source for t in re.findall(r"\w+", mytext)):   # only the author's words, in their order
                    problem(r, "new words", mytext)
            elif kind in ("GLOB", "GMST"):
                if (r.get("FLTV") or r.get("DATA")) != bytes(4):
                    problem(r, "not zero")
            elif kind == "LVLN":
                entries = [r.ref(d[4:8]) for s, d in r.fields if s == "LVLO"]
                if len(entries) != 1 or r.get("LLCT") != b"\1" or won[entries[0]].sig != "LVLN" or "legend" in won[entries[0]].edid.lower():
                    problem(r, "entries", entries)
            elif kind in ("NPC_", "WEAP"):
                now, before = r.refs("KWDA"), old.refs("KWDA")
                gone = [k for k in before if k not in now]
                items = [[(x.ref(d[:4]), d[4:]) for s, d in x.fields if s == "CNTO"] for x in (old, r)]
                if items[0] != items[1]:   # only a quarantined gun and its rounds may change hands, for the normal ones
                    swap = CARRIED.get(r.key, {})
                    if [(swap.get(k, k), n) for k, n in items[0]] != items[1] or gone or [x.ref(d) for x in (old,) for s, d in x.fields if s == "SPLO"] != [r.ref(d) for s, d in r.fields if s == "SPLO"] or r.get("FULL") and \
                            load.text(old.plugin, old.get("FULL"), "FULL") != r.get("FULL").rstrip(b"\0").decode("cp1252"):
                        problem(r, "carried items", items)
                    continue
                if [k for k in before if k in now] != now or u32(r.get("KSIZ")) != len(now) or set(gone) != {FEATURED if kind == "WEAP" else ("fallout4.esm", 0x1CF26C)}:
                    problem(r, "keywords", gone)
                if kind == "NPC_":
                    s0, s1 = ([x.ref(d) for s, d in x.fields if s == "SPLO"] for x in (old, r))
                    if [k for k in s0 if k in s1] != s1 or (u32(r.get("SPCT")) if s1 else 0) != len(s1) or not s1 and r.get("SPCT"):
                        problem(r, "abilities")
                    if "Legendary " + r.get("FULL").rstrip(b"\0").decode() != load.text(old.plugin, old.get("FULL"), "FULL"):
                        problem(r, "name")
            for s, d in r.fields:   # every form ID we can tell apart must exist
                how = P.KINDS.get(kind, {}).get(s)
                if how in ("one", "many"):
                    for i in range(0, len(d) if how == "many" else 4, 4):
                        k = r.ref(d[i:i + 4])
                        if k and k[0] not in load.rank:
                            problem(r, s, "form in a plugin that isn't there", k)

    # What is left in the whole list, with this plugin on top
    left = collections.defaultdict(list)
    for k, r in after.items():
        if r.sig != "OMOD":
            continue
        m = P.Mod(r)
        E = A if m.form == "ARMO" else W
        if r.flags & FLAG:
            left["parts with the star"].append(r.edid)
        for x in m.props:
            q = prop(r, x)
            if q[0] == E["Keywords"] and q[2] == FEATURED:
                left["parts that force the inspect view"].append(r.edid)
            if q[0] == E["Keywords"] and re.search("(?<!dn_)HasLegendary", names.get(q[2], "")):
                left["parts with a legendary keyword"].append(r.edid)
            if q[0] == E["Enchantments"] and re.search("legend", names.get(q[2], ""), re.I):
                left["parts with an effect named legendary"].append("%s (%s)" % (r.edid, names[q[2]]))
    for k, r in after.items():
        if r.sig == "WEAP" and FEATURED in r.refs("KWDA"):
            left["guns that force the inspect view"].append(r.edid)
    for what, who in left.items():
        print("LEFT", what, len(who), sorted(set(who)))
    print(dict(count), "masters", len(mine.masters), "| problems", len(bad))
    for b in bad[:40]:
        print("PROBLEM", *b)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
