"""Build IronManArmorMods.esp from the verdicts in plan.py. See README.md.

usage: PLUGINS=<folder> python3 build.py <output folder>
removed / quarantined  -> recipe makes nothing, loose item leaves the leveled lists; the part itself stays
protection numbers     -> 0 on every part that isn't a weight class
kept                   -> clean names on the part and its loose item
"""
import hashlib
from plan import *
from formids import forms

NAME = 'IronManArmorMods.esp'
OUT = ('removed', 'quarantine')
TEXT = {'FULL': 'strings', 'DESC': 'dlstrings'}
V = {m: judge(m) for m in PARTS}
PROT_KW = PROT + ()
# families whose loose items are named after the mod's internals; the others keep their wording without " Mod"
REDO = {'ODST', 'Stealth suit', 'Chinese stealth suit', 'Chosen of Atom', 'Courser Strigidae', 'Cross 2077', 'Handmaiden', 'Institute Expeditionary Suit', 'Mojave Manhunter',
        'Vertibird flight suit', 'F3metalarmor', 'Gunner Militia', 'Inst_Exoskeleton_R-20'}
LABEL = {'F3metalarmor': 'Classic Metal', 'Inst_Exoskeleton_R-20': 'Institute Exoskeleton'}
def table(p, kind):
    if not hasattr(p, 'tables'): p.tables = {}
    if kind not in p.tables: p.tables[kind] = esp.string_table(open(SD + p.name.rsplit('.', 1)[0] + '_en.' + kind, 'rb').read(), kind != 'strings')
    return p.tables[kind]
def loose_name(x, m):
    if family(m) in REDO: return '%s %s' % (LABEL.get(family(m), family(m)), LOOKS.get(m) or clean(full(m)))
    return clean(re.sub(r'\s+(Mod|MOD)$', '', full(x))).replace('Birght', 'Bright').replace('Minutmen', 'Minutemen').replace('X-01 X-01', 'X-01')

edits = {}      # key -> function(list of (sig, bytes)) -> list
log = []
def zero(m, raw):
    """Protection numbers to 'add 0'."""
    x = bytearray(raw); p = pl(m); ni, np = struct.unpack_from('<II', x); at = 24 + 4 * u32(x, 20); at += 4 + 8 * u32(x, at) + 7 * ni; hit = 0
    for i in range(np):
        o = at + 24 * i; prop = struct.unpack_from('<H', x, o + 8)[0]
        if prop == RATING:
            if any(x[o + 12:o + 20]): hit += 1
            x[o + 4] = 2; x[o + 12:o + 20] = bytes(8)
        elif prop == RESIST and edid(p.key(u32(x, o + 12))).startswith(PROT) and any(x[o + 16:o + 20]): x[o + 4] = 2; x[o + 16:o + 20] = bytes(4); hit += 1
    return bytes(x), hit
# a part often takes its numbers from collections it includes; those that only parts we empty use are emptied too
users = collections.defaultdict(set)
def own(m, top, seen=()):
    for i in attach(m)[1]:
        if i in rec and rec[i][0] == 'OMOD' and i not in seen: users[i].add(top); own(i, top, seen + (i,))
for m in ARMOR_OMODS: own(m, m)
drop = {m for m in PARTS if V[m][2]}
drop |= {i for i, u in users.items() if u and all(t in drop or t in users and users[t] <= drop for t in u)}
shared = {i for i, u in users.items() if i not in drop and u & drop}
names = {}
for m in PARTS:
    if V[m][0] == 'keep' and re.match(r'(mod_(armor_)?synth|synth_gen)', full(m), re.I) is None and full(m).strip():
        n = LOOKS.get(m) or clean(full(m))
        if n != full(m): names[m] = n
gone = {m for m in PARTS if V[m][0] in OUT}
lost, ln = set(), {}
who = collections.defaultdict(set)
for m in PARTS:
    for x in loose(m):
        if x in rec: who[x].add(m)
for x, ms in who.items():
    if ms <= gone: lost.add(x)
    elif rec[x][0] == 'MISC':
        m = sorted((k for k in ms if k not in gone), key=lambda k: (k[0] != x[0], k))[0]
        if V[m][0] == 'keep' and full(x) and (n := loose_name(x, m)) != full(x): ln[x] = n

used = {'fallout4.esm'}; groups = collections.defaultdict(list); made = []
def copy(k, change):
    sig, p = rec[k][:2]; out = []
    for s, x in S(k):
        if p.localized and s in TEXT:
            n = u32(x); x = (table(p, TEXT[s]).get(n, '') if n else '').encode('cp1252', 'replace') + b'\0'
        y = change(s, x)
        if y is None: continue
        if s == 'CVPA': off = range(0, len(y), 8)
        elif s == 'LVLO': off = [4]
        elif s in ('LVLG', 'ONAM', 'LVSG'): off = [0] if len(y) == 4 else []
        elif s == 'LLKC': off = range(0, len(y), 8)
        elif s == 'COED': off = [0]
        else: off = forms(sig, s, y)
        ids = []
        for o in off:
            f = u32(y, o)
            if f and f != 0xFFFFFFFF: r = p.key(f); used.add(r[0]); ids.append((o, r))
        out.append((s, y, ids))
    used.add(k[0]); made.append((sig, k, out))
z = 0
for m in sorted(set(names) | drop):
    raw, hit = zero(m, G(m, 'DATA')[0]) if m in drop else (G(m, 'DATA')[0], 0)
    if not hit and m not in names: continue
    z += bool(hit)
    copy(m, lambda s, x: raw if s == 'DATA' else names[m].encode('cp1252') + b'\0' if s == 'FULL' and m in names else x)
for x in sorted(ln): copy(x, lambda s, v: ln[x].encode('cp1252') + b'\0' if s == 'FULL' else v)
R = sorted({r for m in gone for r in recipe[m]})
for r in R:
    assert keys(r, 'CNAM')[0] in gone
    made.append(('COBJ', r, [('EDID', G(r, 'EDID')[0], []), ('CNAM', bytes(4), [])])); used.add(r[0])
L = 0
for k in sorted(by['LVLI']):
    p = pl(k); hit = [v for v in G(k, 'LVLO') if p.key(u32(v, 4)) in lost]
    if not hit: continue
    L += 1; left = len(G(k, 'LVLO')) - len(hit); skip = [False]
    def ch(s, x):
        if s == 'LVLO': skip[0] = p.key(u32(x, 4)) in lost
        if s in ('LVLO', 'COED') and skip[0]: return None
        if s == 'LLCT': return bytes([left]) if left else None
        return x
    copy(k, ch); log.append((edid(k), len(hit), left))
masters = [q for q in ps if q.name in used]; assert len(masters) == len(used) and len(masters) < 254, (len(masters), used)
index = {q.name: i for i, q in enumerate(masters)}
fidn = lambda r: index[r[0]] << 24 | r[1]
field = lambda s, x: s.encode('latin1') + struct.pack('<H', len(x)) + x
for sig, k, out in made:
    body = b''
    for s, x, ids in out:
        x = bytearray(x); assert len(x) < 65536
        for o, r in ids: struct.pack_into('<I', x, o, fidn(r))
        body += field(s, bytes(x))
    _, p, fl, o, zz = rec[k]; head = p.buf[o - 24:o]
    groups[sig].append((fidn(k), sig.encode() + struct.pack('<III', len(body), fl & ~0x40000, fidn(k)) + head[16:] + body))
blob, count = b'', 0
for sig in ('MISC', 'COBJ', 'LVLI', 'OMOD'):
    r = b''.join(x for _, x in sorted(groups[sig])); count += len(groups[sig]) + 1
    blob += b'GRUP' + struct.pack('<I4siII', 24 + len(r), sig.encode(), 0, 0, 0) + r
h = field('HEDR', struct.pack('<fII', 1.0, count, 0x800)) + field('CNAM', b'AlexDickerson\0') + b''.join(field('MAST', q.display.encode('cp1252') + b'\0') + field('DATA', bytes(8)) for q in masters)
blob = b'TES4' + struct.pack('<IIIIHH', len(h), 0x200, 0, 0, 131, 0) + h + blob
os.makedirs(sys.argv[1], exist_ok=True); open(os.path.join(sys.argv[1], NAME), 'wb').write(blob)
with open(os.path.join(sys.argv[1], 'loose-items.tsv'), 'w') as f:
    for x in sorted(who): f.write('\t'.join([fid(x), full(x), 'out of loot' if x in lost else ln.get(x, '')]) + '\n')
print(NAME, len(blob), hashlib.md5(blob).hexdigest(), {s: len(g) for s, g in groups.items()}, len(masters), 'masters;', z, 'parts lose protection numbers;', len(gone), 'parts out,', len(R), 'recipes,', len(lost), 'loose items;', len(names), 'renamed')
print('collections shared with parts that keep their numbers:', [(edid(i), sorted({V[t][1] for t in users[i] if t in V})) for i in shared][:12], len(shared))
print('lists', log); print('must load after', ps[max(order[pl(k).name] for _, k, _ in made)].display)
