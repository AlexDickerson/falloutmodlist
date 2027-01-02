"""Lists what matters for the power armor gun rule: who starts in a suit and what they carry, and which guns have no family or fire big rounds.

python scan.py <folder with the live plugins and plugins.txt> <game Data folder> <this repo> <output folder>
"""
import collections, os, re, struct, sys
live, data, repo, out = sys.argv[1:5]
sys.path.insert(0, os.path.join(repo, "tools", "outfits"))
import esp
fams = {}
for l in open(os.path.join(repo, "f4se/plugins/gunplay/bullet-time/data/GunFamilies/F4SE/Plugins/IronMan_GunFamilies.txt"), encoding="utf-8"):
    p = l.rstrip().split("|")
    if len(p) == 4 and l[0] != "#": fams[p[0].lower(), int(p[1], 16)] = p[2]
plugins, missing = esp.load_order(None, data, None, copy=live)
print("plugins", len(plugins), "missing", missing[:5])
rec = {}
for p in plugins:
    if p.localized: esp.load_strings(p, data)
    for sig, form, flags, at, size in p.records(("KYWD", "AMMO", "WEAP", "NPC_", "LVLI", "LVLN", "OTFT", "FURN", "FLST")):
        rec[p.key(form)] = (sig, p, p.data(flags, at, size), flags)
def fields(k):
    d = collections.defaultdict(list)
    if k in rec:
        for s, v in esp.subs(rec[k][2]): d[s].append(v)
    return d
def edid(k):
    f = fields(k); return f["EDID"][0].rstrip(b"\0").decode("latin1") if f["EDID"] else str(k)
u = lambda v, o=0: struct.unpack_from("<I", v, o)[0]
def name(k):
    f = fields(k); return " ".join(rec[k][1].text(f["FULL"][0]).split()) if f["FULL"] else ""
def leaves(k, seen):
    if k is None or k in seen or k not in rec: return set()
    seen = seen | {k}
    if rec[k][0] == "WEAP": return {k}
    if rec[k][0] == "LVLI":
        return set().union(*(leaves(rec[k][1].key(u(v, 4)), seen) for v in fields(k)["LVLO"])) if fields(k)["LVLO"] else set()
    return set()
def gun(k):
    d = fields(k)["DNAM"]
    a = d[0][54] if d else -1
    return fams.get(k) or ("melee" if a in range(0, 7) else "thrown" if a in (10, 11) else "OTHER")
def gear(k, seen=()):
    """every weapon an NPC may carry, following templates for inventory"""
    if k is None or k in seen or k not in rec: return set()
    f, p = fields(k), rec[k][1]; seen = (*seen, k)
    if rec[k][0] == "LVLN": return set().union(set(), *(gear(p.key(u(v, 4)), seen) for v in f["LVLO"]))
    acbs = f["ACBS"][0]; use = struct.unpack_from("<H", acbs, 14)[0]
    if use & 0x100:
        t = None
        if f["TPTA"]: t = p.key(u(f["TPTA"][0], 8 * 4))
        t = t or (p.key(u(f["TPLT"][0])) if f["TPLT"] else None)
        if t: return gear(t, seen)
    w = set()
    for v in f["CNTO"]: w |= {(x, edid(p.key(u(v)))) for x in leaves(p.key(u(v)), frozenset())}
    return w
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "npcs.txt"), "w", encoding="utf-8") as f:
    for k, (sig, p, _, _) in sorted(rec.items()):
        if sig != "NPC_" or not fields(k)["PFRN"]: continue
        by = collections.defaultdict(set)
        for x, src in gear(k): by[gun(x), src].add(name(x) or edid(x))
        f.write(f"\n{edid(k)} {k[0]}|{k[1]:06X} last edited by {p.name} use=0x{struct.unpack_from('<H', fields(k)['ACBS'][0], 14)[0]:X} items={[edid(p.key(u(v))) for v in fields(k)['CNTO']]}\n")
        for (fam, src), n in sorted(by.items()): f.write(f"   {fam:8} via {src}: {len(n)}: {'; '.join(sorted(n)[:8])}\n")
        if not by: f.write("   no weapon\n")
kw = lambda k: [edid(rec[k][1].key(x)) for v in fields(k)["KWDA"] for x in struct.unpack(f"<{len(v)//4}I", v)]
with open(os.path.join(out, "guns.tsv"), "w", encoding="utf-8") as f:
    for k, (sig, p, _, fl) in sorted(rec.items()):
        if sig != "WEAP": continue
        d = fields(k)["DNAM"]
        if not d or d[0][54] != 9 or u(d[0], 48) & 0x100000 or not name(k): continue
        am = edid(p.key(u(d[0], 0))) if u(d[0], 0) else "-"
        big = re.search(r"50Cal|20mm|408|25mm|127x|145", am, re.I)
        if k in fams and not big: continue
        f.write("\t".join([fams.get(k, "none"), k[0], f"{k[1]:06X}", edid(k), name(k), am, " ".join(x.replace("WeaponType", "") for x in kw(k) if x.startswith("WeaponType"))]) + "\n")
