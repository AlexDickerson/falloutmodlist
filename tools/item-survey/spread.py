"""Print how uneven the item numbers are, from survey.py's file.

    python -B spread.py items.json.gz [guns|armor|aid|thrown|melee|ammo|parts|effects ...]

Guns are the ones in GunFamilies plus every other playable gun, with the parts of their default build.
"""
import collections, gzip, json, os, re, statistics, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FAMILIES = os.path.join(HERE, "..", "..", "f4se", "plugins", "bullet-time", "data", "GunFamilies", "F4SE",
                        "Plugins", "IronMan_GunFamilies.txt")
D = json.load(gzip.open(sys.argv[1], "rt", encoding="utf-8"))
ASK = sys.argv[2:] or "guns armor aid thrown melee ammo parts effects".split()
P, R = D["plugins"], D["records"]


def val(b, kind, at):
    try:
        return struct.unpack_from("<" + kind, b, at)[0]
    except struct.error:
        return 0


class Rec:
    def __init__(self, key):
        r = R[key]
        self.key, self.t, self.p, self.flags = key, r["t"], r["p"], r["flags"]
        self.all = [(s, v if s in ("EDID", "FULL") else bytes.fromhex(v)) for s, v in r["f"]]
        self.f = {}
        for s, v in self.all:
            self.f.setdefault(s, v)
        self.ed, self.name = self.f.get("EDID", ""), self.f.get("FULL", "")

    def ref(self, raw):
        if not raw:
            return None
        m = P[self.p][1]
        i = raw >> 24
        return "%s:%06X" % (m[i] if i < len(m) else P[self.p][0].lower(), raw & 0xFFFFFF)

    def __getitem__(self, s):
        return self.f.get(s, b"")


def of(*types):
    return [Rec(k) for k, r in R.items() if r["t"] in types]


def spread(v):
    v = sorted(v)
    if not v:
        return "none"
    q = lambda x: v[min(len(v) - 1, int(x * len(v)))]
    return "n%d min %.3g p10 %.3g median %.3g p90 %.3g max %.3g" % (len(v), v[0], q(.1), q(.5), q(.9), v[-1])


def props(key):
    """[(property, value type, function, value)] of a weapon mod, and the mods it includes"""
    r = Rec(key)
    b = r["DATA"]
    inc, n = val(b, "I", 0), val(b, "I", 4)
    q = len(b) - 24 * n
    out = []
    for i in range(n):
        o = q + 24 * i
        kind = b[o]
        v = r.ref(val(b, "I", o + 12)) if kind in (4, 6) else val(b, "f" if kind == 1 else "I", o + 12)
        out.append((val(b, "H", o + 8), kind, b[o + 4], v))
    own = q - 7 * inc
    return out, [r.ref(val(b, "I", own + 7 * i)) for i in range(inc)]


def default_parts(gun):
    best = None
    for s, b in gun.all:
        if s == "OBTS":
            n, e = val(b, "I", 0), b[15]
            build = [gun.ref(val(b, "I", 16 + 4 * e + 2 + 7 * i)) for i in range(n)]
            if best is None or (b[14] and not best[0]):
                best = (b[14], build)
    out, seen, todo = [], set(), list(best[1] if best else [])
    while todo:
        k = todo.pop(0)
        if k in R and k not in seen and R[k]["t"] == "OMOD":
            seen.add(k)
            pr, inc = props(k)
            if inc and not pr:
                todo = inc[:1] + todo       # a random collection: take its first part
            else:
                out += pr
                todo += inc
    return out


def value(base, pr, number):
    v = base
    for p, kind, how, x in pr:
        if p == number and how == 0:
            v = x
    b = v
    for p, kind, how, x in pr:
        if p == number and how == 1:
            v += b * x
        elif p == number and how == 2:
            v += x
    return v


def weapons(types):
    return [r for r in of("WEAP") if len(r["DNAM"]) > 54 and r["DNAM"][54] in types and not r.flags & 4
            and not val(r["DNAM"], "I", 48) & 0x100000 and r.name]


AIM = "minc maxc incr decr delay sneak spring sights rmax rmin hip runaway arc rot iron stab".split()


def guns():
    fam = {}
    for l in open(FAMILIES, encoding="utf-8"):
        if "|" in l and l[0] != "#":
            a, b, c, _ = l.split("|", 3)
            fam[a.lower() + ":" + b.upper()] = c
    rows = []
    for g in weapons({9}):
        if g.key not in fam:
            continue
        d, pr = g["DNAM"], default_parts(g)
        am = g.ref(val(g["WAMD"], "I", 0))
        for p, kind, how, x in pr:
            if p == 32 and how == 0:
                am = x
        if am not in R:
            continue
        a = Rec(am)["DNAM"]
        aim = {n: value(val(a, "I" if n in ("delay", "runaway") else "f", 4 * i), pr, [33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 66][i]) for i, n in enumerate(AIM)}
        rows.append(dict(aim, name=g.name, key=g.key, fam=fam[g.key], am=Rec(am).ed, kick=(aim["rmax"] + aim["rmin"]) / 2,
                         rngmin=value(val(d, "f", 16), pr, 2), rngmax=value(val(d, "f", 20), pr, 3), far=value(val(d, "f", 32), pr, 6),
                         ap=value(val(d, "f", 112), pr, 79), price=value(val(d, "I", 63), pr, 29), base=val(d, "I", 63),
                         ads=value(val(g["FNAM"], "f", 24), pr, 83), auto=int(any(p[0] == 25 and p[3] for p in pr))))
    print("GUNS", len(rows), "aim models", len({r["am"] for r in rows}), "most used", collections.Counter(r["am"] for r in rows).most_common(8))
    cols = "kick sights hip minc maxc incr iron stab rngmin rngmax far ap ads price base".split()
    for f in sorted({r["fam"] for r in rows}):
        l = [r for r in rows if r["fam"] == f]
        if len(l) < 5:
            continue
        print("==", f, len(l))
        for c in cols:
            s = sorted(l, key=lambda r: r[c])
            print("  %-7s %s | low %s | high %s" % (c, spread([r[c] for r in l]), "; ".join("%s %.3g" % (r["name"], r[c]) for r in s[:2]),
                                                    "; ".join("%s %.3g" % (r["name"], r[c]) for r in s[-3:])))
    flat = [r for r in rows if r["kick"] <= 0.01]
    print("no kick at all", len(flat), [r["name"] for r in flat][:20])
    for n in ("M4A1", "AKM", "AK-74M", "HK MP5", "Glock 19", "M249 SAW", "HK G3", "AK-47", "M16A2"):
        for r in rows:
            if r["name"] == n:
                print("  ", n, r["key"].split(":")[0], " ".join("%s %.3g" % (c, r[c]) for c in cols))


def armor():
    rows = []
    for a in of("ARMO"):
        slots = val(a["BOD2"], "I", 0)
        if a.flags & 4 or not a.name or not slots:
            continue
        rows.append((a, val(a["DATA"], "i", 0), val(a["DATA"], "f", 4), val(a["FNAM"], "H", 0), slots, "EITM" in a.f))
    print("ARMOR", len(rows))
    kinds = {"body, whole outfit": lambda s: s & 8 and s & 0x800, "body, under armor": lambda s: s & 8 and not s & 0x800,
             "chest piece": lambda s: s & 0x800 and not s & 8, "arm": lambda s: s & 0x3000 and not s & 0x808, "leg": lambda s: s & 0xC000 and not s & 0x808,
             "head": lambda s: s & 7 and not s & 8, "face": lambda s: s & 0x70000 and not s & 0xF, "backpack or extra slot": lambda s: not s & 0x7FFFF or not s & 0x7FFF}
    for n, test in kinds.items():
        l = [r for r in rows if test(r[4])]
        print("==", n, len(l))
        for ar in sorted({r[3] for r in l}):
            m = [r for r in l if r[3] == ar]
            if len(m) >= 5:
                by = sorted(m, key=lambda r: r[2])
                print("  AR", ar, "weight", spread([r[2] for r in m]), "| price", spread([r[1] for r in m]), "| light", [(r[0].name, round(r[2], 1)) for r in by[:2]], "heavy", [(r[0].name, round(r[2], 1)) for r in by[-3:]],
                      "dear", [(r[0].name, r[1]) for r in sorted(m, key=lambda r: r[1])[-3:]])
    print("weight 0:", sum(not r[2] for r in rows), "price 0:", sum(not r[1] for r in rows), "with a built-in effect:", sum(r[5] for r in rows))
    print("tagged names", collections.Counter(m[0] for r in rows for m in [re.match(r"[\[\(\{|<][^\]\)\}|>]*.", r[0].name)] if m).most_common(12))


def effects_of(r):
    out, cur = [], None
    for s, b in r.all:
        if s == "EFID":
            cur = r.ref(val(b, "I", 0))
        elif s == "EFIT":
            out.append((Rec(cur).ed if cur in R else "?", round(val(b, "f", 0), 2), val(b, "I", 8)))
    return out


def aid():
    l = [a for a in of("ALCH") if a.name and not a.flags & 4]
    food = [a for a in l if val(a["ENIT"], "I", 4) & 2]
    print("AID", len(l), "food", len(food), "food weight", spread([val(a["DATA"], "f", 0) for a in food]), "food price", spread([val(a["ENIT"], "i", 0) for a in food]))
    for a in l:
        if a not in food:
            print("  %s | %s | price %d weight %.2f | %s" % (a.name, P[a.p][0], val(a["ENIT"], "i", 0), val(a["DATA"], "f", 0),
                                                            "; ".join("%s %g/%ds" % e for e in effects_of(a)[:5])))
    heal = [(sum(m * max(d, 1) for e, m, d in effects_of(a) if re.search("health|heal", e, re.I) and not re.search("damage", e, re.I)), a.name) for a in food]
    print("food healing", spread([h for h, _ in heal]), sorted(heal)[-6:])


def thrown():
    print("THROWN")
    for g in weapons({10, 11}):
        pr = Rec(k) if (k := g.ref(val(g["FNAM"], "I", 29))) in R else None
        x = pr and pr.ref(val(pr["DNAM"], "I", 32))
        e = Rec(x) if x in R else None
        types = [(Rec(e.ref(val(e["DAMA"], "I", i))).ed if e.ref(val(e["DAMA"], "I", i)) in R else e.ref(val(e["DAMA"], "I", i)), val(e["DAMA"], "I", i + 4)) for i in range(0, len(e["DAMA"]), 8)] if e else []
        print("  %s | %s | %s | price %d weight %.2f gun dmg %d | blast %s dmg %g radius %g-%g %s" % (
            g.name, g.key.split(":")[0], "mine" if g["DNAM"][54] == 11 else "grenade", val(g["DNAM"], "I", 63), val(g["DNAM"], "f", 59),
            val(g["DNAM"], "H", 67), e.ed if e else None, val(e["DATA"], "f", 28) if e else 0, val(e["DATA"], "f", 32) if e else 0, val(e["DATA"], "f", 36) if e else 0, types))


def melee():
    l = weapons(set(range(7)))
    print("MELEE", len(l))
    for g in sorted(l, key=lambda g: (g["DNAM"][54] > 4, -val(g["DNAM"], "H", 67))):
        d = g["DNAM"]
        print("  %s | %s | type %d dmg %d speed %.2f reach %.2f weight %.1f price %d" % (g.name, g.key.split(":")[0], d[54], val(d, "H", 67), val(d, "f", 4), val(d, "f", 12), val(d, "f", 59), val(d, "I", 63)))


def ammo():
    l = [a for a in of("AMMO") if a.name and not a["DNAM"][4] & 2]
    print("AMMO", len(l))
    for a in sorted(l, key=lambda a: a.name):
        print("  %s | %s | price %d weight %.4f dmg %g" % (a.name, a.key.split(":")[0], val(a["DATA"], "I", 0), val(a["DATA"], "f", 4), val(a["DNAM"], "f", 8)))


def parts():
    loose = {r.ref(val(r["LNAM"], "I", 0)) for r in of("OMOD") if r["LNAM"]}
    l = [Rec(k) for k in loose if k in R]
    print("LOOSE MODS", len(l), "price", spread([val(m["DATA"], "I", 0) for m in l]), "weight", spread([val(m["DATA"], "f", 4) for m in l]))
    other = [m for m in of("MISC") if m.key not in loose and m.name]
    print("OTHER MISC", len(other), "price", spread([val(m["DATA"], "I", 0) for m in other]), "weight", spread([val(m["DATA"], "f", 4) for m in other]))
    for prop, n in ((41, "kick max"), (42, "kick min"), (43, "hip kick"), (33, "min cone"), (34, "max cone"), (3, "max range"), (29, "price"), (83, "aim time"), (79, "AP")):
        v = [x for r in of("OMOD") if r["LNAM"] for p, k, how, x in props(r.key)[0] if p == prop and how == 1]
        print("parts changing", n, "by a share:", spread(v))


def effects():
    seen = collections.defaultdict(list)
    for a in of("ARMO"):
        if not a.flags & 4 and a.name and (k := a.ref(val(a["EITM"], "I", 0))) in R:
            for e, m, d in effects_of(Rec(k)):
                seen[e].append((m, a.name))
    print("BUILT-IN EFFECTS ON WORN ITEMS")
    for e, l in sorted(seen.items(), key=lambda x: -len(x[1]))[:45]:
        print("  %s x%d %s max: %s" % (e, len(l), spread([m for m, _ in l]), max(l)[1]))


none = lambda: None
for what in ASK:
    try:
        globals()[what]()
    except Exception as error:
        print("FAILED", what, repr(error))
