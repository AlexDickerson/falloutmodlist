"""Follow-up questions to spread.py: python -B gaps.py items.json.gz <file with the keys of the ordinary guns>"""
import re, sys
FILE, PLAIN = sys.argv[1], {l.strip() for l in open(sys.argv[2])}
sys.argv = ["spread.py", FILE, "none"]
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "spread.py"), encoding="utf-8").read())

ENERGY = "fallout4.esm:060A81"


def types(r, field="DAMA"):
    b = r[field]
    return {r.ref(val(b, "I", i)): val(b, "I", i + 4) for i in range(0, len(b) - 7, 8)}


def kick(g, pr):
    am = g.ref(val(g["WAMD"], "I", 0))
    for p, k, how, x in pr:
        if p == 32 and how == 0:
            am = x
    if am not in R:
        return None
    a = Rec(am)["DNAM"]
    return (value(val(a, "f", 32), pr, 41) + value(val(a, "f", 36), pr, 42)) / 2, value(val(a, "f", 0), pr, 33)


print("KICK AND CONE BY ROUND, ordinary guns")
by = collections.defaultdict(list)
heavy = []
for g in weapons({9}):
    if g.key not in PLAIN:
        continue
    d, pr = g["DNAM"], default_parts(g)
    ammo = g.ref(val(d, "I", 0))
    for p, k, how, x in pr:
        if p == 62 and x:
            ammo = x
    am = Rec(ammo).name if ammo in R else "?"
    k = kick(g, pr)
    if k:
        by[am].append((round(k[0], 2), round(k[1], 1), g.name, g.key.split(":")[0]))
    dmg = val(d, "H", 67)
    if dmg or types(g) or (ammo in R and not val(Rec(ammo)["DNAM"], "f", 8)):
        heavy.append((g.name, g.key.split(":")[0], am, dmg, {str(a).split(":")[1]: b for a, b in types(g).items()}, "parts change type damage: " + str([(how, x) for p, k2, how, x in pr if p in (28, 77)][:4]),
                      "price %d weight %.1f" % (val(d, "I", 63), val(d, "f", 59))))
for am, l in sorted(by.items(), key=lambda x: -len(x[1])):
    if len(l) >= 5:
        l.sort()
        print(" ", am, "kick", spread([x[0] for x in l]), "| cone", spread([x[1] for x in l]), "| low", l[:2], "high", l[-3:])
print("GUNS WITH DAMAGE ON THE GUN OR NONE ON THE ROUND", len(heavy))
for h in sorted(heavy, key=lambda h: h[2]):
    print("  ", *h, sep=" | ")
print("OUT OF RANGE DAMAGE NOT BELOW NORMAL")
for g in weapons({9}):
    f = value(val(g["DNAM"], "f", 32), default_parts(g), 6)
    if f >= 1:
        print("  ", g.name, g.key, f, "record", P[g.p][0])
print("WORN ITEMS, ENERGY RATING BY ARMOR RATING (body, whole outfit / chest)")
for n, test in (("outfit", lambda s: s & 8 and s & 0x800), ("chest", lambda s: s & 0x800 and not s & 8)):
    l = [(val(a["FNAM"], "H", 0), types(a).get(ENERGY, 0), a.name) for a in of("ARMO") if not a.flags & 4 and a.name and test(val(a["BOD2"], "I", 0))]
    for ar in (0, 10, 30, 50, 100):
        m = sorted(x[1:] for x in l if x[0] == ar)
        if m:
            print("  ", n, ar, spread([x[0] for x in m]), "high", m[-3:])
print("AID THAT TOUCHES DAMAGE, ARMOR, HEALTH OR AP")
for a in of("ALCH"):
    if a.name and not a.flags & 4:
        e = [x for x in effects_of(a) if re.search("resistdamage|damageresist|damagechem|extradamage|fortifyhealth|fortify.*damage|psycho|actionpoint|resistenergy|slowtime|jet", x[0], re.I) and x[1] and x[2] < 1e5]
        if e:
            print("  ", a.name, "|", P[a.p][0], "| price", val(a["ENIT"], "i", 0), "|", "; ".join("%s %g/%ds" % x for x in e[:5]))
r = []
for a in of("ALCH"):
    h = sum(m * max(d, 1) for e, m, d in effects_of(a) if re.match("Restore ?Health", e, re.I))
    if a.name and not a.flags & 4 and h:
        r.append((h, a.name, val(a["ENIT"], "i", 0), P[a.p][0]))
print("RESTORED HEALTH", len(r), spread([x[0] for x in r]), "low", sorted(r)[:3], "high", sorted(r)[-12:])
print("LEGENDARY AND UNIQUE PARTS")
leg = [m for m in of("OMOD") if re.search("legendary", m.ed, re.I)]
c = collections.Counter()
for m in leg:
    pr = props(m.key)[0]
    for p in {x[0] for x in pr}:
        c[p] += 1
print("  legendary records", len(leg), "from", collections.Counter(P[m.p][0] for m in leg).most_common(8), "properties", c.most_common(14))
uniq = [g for g in weapons({9}) if g.key not in PLAIN]
u = []
for g in uniq:
    pr = default_parts(g)
    x = [(how, round(v, 2) if isinstance(v, float) else v) for p, k, how, v in pr if p == 28 and how]
    if x:
        u.append((g.name, x))
print("  playable guns outside the ordinary list", len(uniq), "with a flat or share damage bonus", len(u), u[:30])
print("  with an enchantment from parts", sum(any(p[0] == 65 for p in default_parts(g)) for g in uniq))
print("STATED ZOOM AGAINST THE ZOOM RECORD (field of view multiplier)")
z = collections.defaultdict(list)
for m in of("OMOD"):
    n = re.search(r"\b(\d{1,2}(?:\.\d)?)x\b", m.name, re.I)
    if n and not re.search(r"x\d|mm", m.name):
        for p, k, how, x in props(m.key)[0]:
            if p == 67 and x in R:
                z[float(n[1])].append((round(val(Rec(x)["GNAM"], "f", 0), 2), m.name))
for n, l in sorted(z.items()):
    print("  ", n, "x", spread([x[0] for x in l]), min(l), max(l))
print("TURRET WEAPONS")
for g in of("WEAP"):
    if re.search("turret", g.ed, re.I) and len(g["DNAM"]) > 70:
        a = g.ref(val(g["DNAM"], "I", 0))
        print("  ", g.ed, P[g.p][0], "dmg", val(g["DNAM"], "H", 67), "round", Rec(a).name if a in R else None, val(Rec(a)["DNAM"], "f", 8) if a in R else 0)
