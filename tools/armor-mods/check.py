"""Compare IronManArmorMods.esp with the records it overrides, field by field.
usage: PLUGINS=<folder> python3 check.py <IronManArmorMods.esp>   (makes a temporary folder of links beside it)"""
import os, sys, subprocess, tempfile
if 'CHECK' not in os.environ:
    src = os.path.abspath(os.environ['PLUGINS']); d = tempfile.mkdtemp()
    for f in os.listdir(src):
        if f != 'plugins.txt' and f != 'loadorder.txt': os.symlink(os.path.join(src, f), os.path.join(d, f))
    os.symlink(os.path.abspath(sys.argv[1]), os.path.join(d, 'IronManArmorMods.esp'))
    for f in ('plugins.txt', 'loadorder.txt'):
        s = open(os.path.join(src, f), encoding='utf-8-sig').read().rstrip('\n').split('\n'); star = '*' if f == 'plugins.txt' else ''
        i = next(i for i, x in enumerate(s) if x.strip().lower() == star + 'ironmanarmortiers.esp'); s.insert(i + 1, star + 'IronManArmorMods.esp')
        open(os.path.join(d, f), 'w', encoding='utf-8').write('\n'.join(s) + '\n')
    env = dict(os.environ, CHECK='1', PLUGINS=d); sys.exit(subprocess.call([sys.executable, __file__] + sys.argv[1:], env=env))
os.environ['SKIP'] = '-'
from adata import *
me = byname['ironmanarmormods.esp']; bad, n = [], collections.Counter()
def norm(p, sig, s, x):
    """A field with its form IDs written as plugin + number."""
    from formids import forms
    off = {'CVPA': range(0, len(x), 8), 'LLKC': range(0, len(x), 8), 'LVLO': [4], 'COED': [0], 'LVLG': [0], 'LVSG': [0], 'ONAM': [0]}.get(s)
    if off is None: off = forms(sig, s, x)
    return bytes(b for i, b in enumerate(x) if not any(o <= i < o + 4 for o in off)), tuple(p.key(u32(x, o)) for o in off if o + 4 <= len(x) and u32(x, o))
def text(p, s, x):
    if not p.localized: return x.rstrip(b'\0').decode('cp1252')
    if not hasattr(p, 'dl'): p.dl = esp.string_table(open(SD + p.name.rsplit('.', 1)[0] + '_en.dlstrings', 'rb').read(), True)
    return (p.strings if s == 'FULL' else p.dl).get(u32(x), '')
for sig, pos, size in me.groups():
    for r in me.walk(pos + 24, pos + size):
        k = me.key(r[1]); q = [x for x in hist[k] if x != me.name]
        if not q: bad.append((k, 'new record')); continue
        if hist[k][-1] != me.name: bad.append((k, 'overridden later by', hist[k][-1]))
        p = byname[q[-1]]; old = None
        for g, a, b in p.groups():
            if g == sig:
                if not hasattr(p, 'ix'): p.ix = {}
                if g not in p.ix: p.ix[g] = {p.key(x[1]): x for x in p.walk(a + 24, a + b) if x[0] == g}
                old = p.ix[g][k]
        A = list(subs(p.data(*old[2:5]))); B = list(subs(me.data(*r[2:5]))); n[sig] += 1
        if sig == 'COBJ':
            if [s for s, _ in B] != ['EDID', 'CNAM'] or any(B[1][1]): bad.append((k, 'recipe'))
            continue
        for s in ('FULL', 'DESC'):
            a, b = [[text(P, s, x) for t, x in L if t == s] for P, L in ((p, A), (me, B))]
            if a != b: n[sig + ' ' + s] += 1
            if s == 'DESC' and a != b or s == 'FULL' and (not b or not b[0].strip() or re.match(r'[\[(]', b[0])) and a != b: bad.append((k, s, a, b))
        a, b = [[(s, norm(P, sig, s, x)) for s, x in L if s not in ('FULL', 'DESC')] for P, L in ((p, A), (me, B))]
        if sig == 'LVLI': a, b = [[t for t in x if t[0] not in ('LVLO', 'LLCT', 'COED')] for x in (a, b)]
        if sig == 'OMOD':
            da, db_ = [next(x for s, x in L if s == 'DATA') for L in (A, B)]
            a, b = [[t for t in x if t[0] != 'DATA'] for x in (a, b)]
            def parse(P, raw):
                ni, np = struct.unpack_from('<II', raw); at = 24 + 4 * u32(raw, 20); at += 4 + 8 * u32(raw, at)
                inc = [(P.key(u32(raw, at + 7 * i)), raw[at + 7 * i + 4:at + 7 * i + 7]) for i in range(ni)]
                return raw[8:16], P.key(u32(raw, 16)), [P.key(u32(raw, 24 + 4 * i)) for i in range(u32(raw, 20))], inc, props(P, raw, at + 7 * ni, np)
            x, y = parse(p, da), parse(me, db_); hit = 0
            if x[:4] != y[:4] or len(x[4]) != len(y[4]): bad.append((k, 'part data'))
            for i, j in zip(x[4], y[4]):
                if i == j: continue
                hit = 1
                if not (i[0] == j[0] == RATING and j[1:3] == (2, 0) or i[0] == j[0] == RESIST and i[2] == j[2] and edid(i[2]).startswith(('dtPhys', 'dtEn', 'dtEl', 'dtFire', 'dtCryo')) and j[3] == 0): bad.append((k, i, j))
            n['OMOD numbers'] += hit
        if a != b: bad.append((k, sig, [x for x in zip(a, b) if x[0] != x[1]][:2]))
print(dict(n), len(bad), 'problems'); [print(x) for x in bad[:15]]
left = collections.Counter()
import plan
for m in PARTS:
    v = plan.judge(m)
    if v[1] == 'weight class' or v[0] == 'internal': continue
    e = effects(m)
    if e['rating'] or e['energy'] or any(x.startswith(plan.PROT) for x in e['other']): left[v[0], v[1]] += 1; print('still protects', fid(m), full(m), e['rating'], e['energy'], e['other']) if sum(left.values()) < 8 else 0
print('parts still adding protection outside the weight classes:', dict(left))
print('recipes that still make a removed part:', sum(1 for m in PARTS if plan.judge(m)[0] in ('removed', 'quarantine') and recipe[m]))
