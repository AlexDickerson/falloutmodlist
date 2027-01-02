"""Compare the list after the merge with the list before it, record by record.

    python verify.py <old snapshot> <profile> <survey.json> <build folder> <gun plugin> ...

Every record that should have come over must have the same fields as its winning version before, except for the
links, which must lead to the same record, and the text and scripts left out on purpose. Uses scan.py to look for
links the build may have missed.
"""
import sys, os, json, shutil, struct, collections, tempfile
from db import DB, is_dev
from esp import Plugin
from build import NAME, BANNED, gun_list
from scan import candidates
from names import RULES
from select_records import graphs, own_graph
snap, prof, survey, out, *guns = sys.argv[1:]
guns = {g.lower() for g in gun_list(guns)}
ids = {}; new_of = {}
for l in open(f'{out}/ids.tsv', encoding='utf-8').read().splitlines()[1:]:
    a, old, new, t, e = l.split('\t'); ids[(a.lower(), int(old, 16))] = (NAME.lower(), int(new, 16))
back = {v: k for k, v in ids.items()}; assert len(back) == len(ids)
rep = json.load(open(f'{out}/report.json')); empty = set(rep['empty'])
old = DB(snap, prof, survey); renamed = {(a, b): c for a, b, c in rep.get('renamed', [])}
t = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(out))); files = {f.lower(): f for f in os.listdir(snap)}
rows = json.load(open(survey)); mod = {r['plugin'].lower(): r for r in rows}; order = []
for n in [l.strip() for l in open(f'{prof}/loadorder.txt', encoding='utf-8-sig') if l[:1] not in '#\n']:
    if n.lower() not in mod or n.lower() in guns | empty: continue
    if n.lower() == rep['before']: order += [old.p[m].name for m in rep['move_up']] + [NAME]
    if n.lower() in rep['move_up']: continue
    order.append(n)
for n in order:
    src = f'{out}/{n}' if os.path.exists(f'{out}/{n}') else f'{snap}/{files[n.lower()]}'
    try: os.link(src, f'{t}/{n}')
    except OSError: shutil.copyfile(src, f'{t}/{n}')         # another drive
open(f'{t}/loadorder.txt', 'w').write('\n'.join(order)); json.dump([r for r in rows if r['plugin'].lower() not in guns | empty] + [dict(plugin=NAME, mod='merge')], open(f'{t}/s.json', 'w'))
new = DB(t, t, f'{t}/s.json')
bad = collections.Counter(); ex = {}
def fail(w, x): bad[w] += 1; ex.setdefault(w, []).append(x)
# masters load before the plugins that need them
for n in new.order:
    for m in new.p[n].masters:
        if m.lower() in new.pos and new.pos[m.lower()] > new.pos[n]: fail('master loads later', (n, m))
        if m.lower() in guns: fail('gun mod still a master', (n, m))
same = 0; game = {}
for dev in (False, True):
    for k in old.ver:
        w = old.win(k, dev)
        if not w: continue
        k2 = ids.get(k, k)
        over = list(k) in rep.get('overrides', [])
        if k[0] not in guns and w[0] in guns and not over:                     # a gun mod's change to the game or another mod: left out
            w = next(((n, r) for n, r in reversed(old.ver[k]) if n not in guns and (dev or n not in old.dev)), None); game[k] = 1
            if not w: continue
        if k[0] in guns and k not in ids: continue
        x = new.win(k2, dev)
        if not x: fail('record lost', (k, w[0])); continue
        (n, r), (m, q) = w, x
        if r is q or r.raw == q.raw and old.p[n].masters == new.p[m].masters: same += 1; continue
        A, B = r.fields(), q.fields()
        moved = k in ids or over
        if r.flags & ~0x40000 != q.flags & ~0x40000 or r.vc != q.vc or r.sig != q.sig: fail('header differs', (k, n, m))
        cut = {x[3] for x in rep.get('links dropped', []) if x[0] == n} | {x[1] for x in rep.get('conditions dropped', []) + rep.get('conditions never true', [])}
        if moved and r.edid not in rep['whole']: A = [f for f in A if f[0] != b'VMAD']
        if k in ids and r.sig == b'INNR' and q.edid.startswith('IronMan_') and (k[0], r.edid) in RULES:            # our own version of a naming rule
            same += 1; continue
        if len(A) != len(B):
            (None if r.edid in cut else fail('field count', (k, r.edid, n, m))); continue
        for (f, a), (g, b) in zip(A, B):
            if f != g: fail('field order', (k, n)); break
            if f == b'FULL' and moved and renamed.get((r.edid, a.rstrip(b'\0').decode('cp1252'))) == b.rstrip(b'\0').decode('cp1252'): continue
            if f == b'DESC' and moved and b == b'\0': continue
            if f == b'KSIZ' and [4*struct.unpack('<I', b)[0]] == [len(z) for y, z in B[B.index((g, b)):][1:2] if y == b'KWDA']: continue     # some authors miscount
            if len(a) != len(b):
                if r.edid not in cut: fail('field length', (k, r.edid, f, n, m))
                continue
            s1, s2 = bytearray(a), bytearray(b)
            L1 = old.field(old.p[n], r.sig.decode(), f.decode('latin1'), a); L2 = new.field(new.p[m], q.sig.decode(), f.decode('latin1'), b)
            if [(o, ids.get(z, z)) for o, z in L1] != [(o, z) for o, z in L2]:
                if r.edid not in cut: fail('link differs', (k, r.edid, f, n, m))
                continue
            for o, _ in L1: s1[o:o+4] = s2[o:o+4] = b'\0\0\0\0'
            if s1 != s2: fail('data differs', (k, r.edid, f, n, m))
        else: same += 1
# an animation graph of a gun mod needs every IDLE record it had before
def idles(db): return collections.Counter(own_graph(db.win(k)[1]) for k in db.ver if db.win(k))
used = set().union(*(graphs(new.win(k)[1]) for k in new.ver if new.win(k))); before, after = idles(old), idles(new)
for g in sorted(used & set(before) - {None}):
    if before[g] != after[g]: fail('animation graph lost records', (g, before[g], after[g]))
known = {n: {r.fid & 0xffffff for r in old.p[n].recs if old.p[n].owner(r.fid)[0] == n} for n in guns}
miss = collections.Counter()
for n in old.order:
    p = old.p[n]
    if n in guns or n not in {x[0] for x in rep['plugins changed']}: 
        if n not in guns: continue
    for r, f, i, o, x, L in candidates(p, known, guns):
        if any(abs(o - z) < 4 for z, _ in old.field(p, r.sig.decode(), f.decode('latin1'), r.fields()[i][1])): continue
        if r.sig.decode() in BANNED: continue
        miss[(r.sig.decode(), f.decode('latin1'), o)] += 1
p = new.p[NAME.lower()]
if {r.sig.decode() for r in p.recs if r.sig != b'LVLI' or back[p.owner(r.fid)][0] in guns} & BANNED: fail('banned type', 1)
for r in p.recs:
    if r.get(b'VMAD') and r.edid not in rep['whole']: fail('script in the merged plugin', r.edid)
print('compared and equal', same, '| changes to other files left out', len(game)); print('faults', dict(bad)); [print(' ', w, v[:5]) for w, v in ex.items()]
print('link-like numbers outside the known places (look at these):', dict(miss))
print('broken links: before', len(old.broken), 'after', len(new.broken), sorted(new.broken - {b for b in old.broken})[:10])
shutil.rmtree(t); sys.exit(bool(bad))
