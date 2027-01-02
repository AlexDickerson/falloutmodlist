import sys, os, collections, json
from esp import Plugin
snap, prof, out = sys.argv[1:4]
man = {}
for l in open(f'{snap}/manifest.tsv', encoding='utf-8-sig'):
    p = l.rstrip('\n').split('\t')
    man[p[0].lower()] = p[1]
sec, buf = {}, []
for l in open(f'{prof}/modlist.txt', encoding='utf-8-sig'):
    l = l.rstrip('\n')
    if not l or l[0] == '#': continue
    n = l[1:]
    if n.endswith('_separator'):
        for m in buf: sec[m] = n[:-10]
        buf = []
    else: buf.append(n)
act = [l[1:].strip() for l in open(f'{prof}/plugins.txt', encoding='utf-8-sig') if l[:1] == '*']
files = {f.lower(): f for f in os.listdir(snap)}
rows, P = [], {}
for a in act:
    if a.lower() not in files: print('MISSING', a); continue
    p = Plugin(f'{snap}/{files[a.lower()]}', a); P[a.lower()] = p
    new = collections.Counter(); ov = collections.Counter()
    for r in p.recs:
        (new if p.owner(r.fid)[0] == a.lower() else ov)[r.sig.decode()] += 1
    mod = man.get(a.lower(), '?')
    rows.append(dict(plugin=a, mod=mod, section=sec.get(mod, '?'), light=p.light, esm=bool(p.flags & 1), loc=bool(p.flags & 0x80),
        new=dict(new), ov=dict(ov), masters=p.masters, size=os.path.getsize(f'{snap}/{files[a.lower()]}')))
json.dump(rows, open(out, 'w'), indent=0)
bysec = collections.defaultdict(list)
for r in rows: bysec[r['section']].append(r)
for s, rs in bysec.items():
    print(f"## {s}: {len(rs)} plugins, {sum('WEAP' in r['new'] for r in rs)} add WEAP, light {sum(r['light'] for r in rs)}, new {sum(sum(r['new'].values()) for r in rs)}")
