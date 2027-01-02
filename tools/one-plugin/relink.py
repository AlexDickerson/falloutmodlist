"""Move the test plugins over to the combined plugin.

    python relink.py <plugin folder> <links.tsv> <ids.tsv> <output folder>

Takes the "dev" and "personal" plugins of order.tsv, replaces the merged plugins among their masters with IronMan.esp and
renumbers every link and override to match. Structure and field order stay. <links.tsv> is links-dump's output for them.
Writes the new plugins and relink.json, and exits with 1 if anything could not be carried over.
"""
import collections, csv, json, os, struct, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(__file__), '..', 'gun-merge')]
from esp import Plugin, pack_fields, fields
import links
from combine import NAME, BY_MUTAGEN, WEATHER, LABEL_IS_FORM

def link_offsets(p, r, mine, merged, problems):
    """(field, value, {offset: target}) for each field of a record, as combine.py finds links."""
    sig = r.sig.decode()
    for a, v in r.fields():
        f = a.decode('latin1'); at = {}
        if f'{sig}:{f}' in BY_MUTAGEN:
            i = 0
            while i <= len(v) - 4:
                u = struct.unpack_from('<I', v, i)[0]
                if u and u >> 24 <= len(p.masters) and p.owner(u) in mine:
                    at[i] = p.owner(u); i += 4
                else: i += 1
        if sig == 'WTHR':
            for i in range(min(WEATHER.get(f, 0), len(v) // 4)):
                u = struct.unpack_from('<I', v, i * 4)[0]
                if u: at[i * 4] = p.owner(u)
        try: offs = links.offsets(sig, f, v)
        except Exception:
            problems[f'unreadable field {sig} {f} {p.name}'] += 1; offs = []
        for o in offs:
            u = struct.unpack_from('<I', v, o)[0]
            if not u: continue
            q = p.owner(u)
            if f in links.MAYBE and q not in mine and q[0] not in merged: continue
            at[o] = q
        yield a, v, at

def relink(p, seen, ids, merged, tools, problems):
    """The plugin's bytes with the merged masters replaced by NAME, or None if it doesn't touch them."""
    if not any(m.lower() in merged for m in p.masters): return None
    masters = [m for m in p.masters if m.lower() not in merged]
    at = next((i for i, m in enumerate(masters) if m.lower() in tools), len(masters))
    masters.insert(at, NAME)
    index = {m.lower(): i for i, m in enumerate(masters)}
    own = p.name.lower()
    index[own] = len(masters)

    def number(q, where):
        if q[0] in merged:
            if q not in ids:
                problems[f'{p.name}: no record {q[0]} {q[1]:06X} ({where})'] += 1; return 0
            q = (NAME.lower(), ids[q])
        return index[q[0]] << 24 | q[1]

    def record(r):
        k = p.owner(r.fid); mine = seen.get((own, *k), set()); out = []
        for a, v, found in link_offsets(p, r, mine, merged, problems):
            b = bytearray(v)
            for o, q in found.items():
                if q[0] not in index and q[0] not in merged: continue    # a link to nowhere stays as it is
                struct.pack_into('<I', b, o, number(q, f'{r.sig.decode()} {a.decode("latin1")}'))
            out.append((a, bytes(b)))
        d = pack_fields(out)
        if k[0] in merged and r.sig == b'CELL' and k in ids and ids[k] % 100 != k[1] % 100:
            problems[f'{p.name}: interior cell {k[0]} {k[1]:06X} would belong in another block'] += 1
        return struct.pack('<4sIIIQ', r.sig, len(d), r.flags & ~0x40000, number(k, 'record id'), r.vc) + d

    recs = iter(p.recs)
    def walk(b, i, end):
        o = b''
        while i < end:
            sig, size, label, typ = struct.unpack_from('<4sIII', b, i)
            if sig == b'GRUP':
                body = walk(b, i + 24, i + size)
                if typ in LABEL_IS_FORM: label = number(p.owner(label), 'group')
                o += struct.pack('<4sII', sig, len(body) + 24, label) + b[i + 12:i + 24] + body; i += size
            else:
                o += record(next(recs)); i += 24 + size
        return o

    b = open(p.path, 'rb').read()
    head = []
    for a, v in fields(p.tes4):
        if a == b'MAST' or (a == b'DATA' and head is not None): continue
        if a == b'ONAM': problems[f'{p.name}: header override list not carried over'] += 1; continue
        head.append((a, v))
    mast = []
    for m in masters: mast += [(b'MAST', m.encode('cp1252') + b'\0'), (b'DATA', bytes(8))]
    cut = next((i for i, (a, _) in enumerate(head) if a in (b'INTV', b'INCC')), len(head))
    d = pack_fields(head[:cut] + mast + head[cut:])
    body = walk(b, 24 + len(p.tes4), len(b))
    return b[:4] + struct.pack('<I', len(d)) + b[8:24] + d + body

def main(argv):
    data, linkfile, idfile, out = argv
    order = [l.rstrip('\n').split('\t') for l in open(f'{data}/order.tsv', encoding='utf-8')]
    merged = {n.lower() for n, kind, *_ in order if kind == 'real'}
    tools = {n.lower() for n, kind, *_ in order if kind in ('dev', 'personal')}
    with open(idfile, encoding='utf-8', newline='') as f:
        ids = {(r['plugin'].lower(), int(r['old'], 16)): int(r['new'], 16) for r in csv.DictReader(f, delimiter='\t')}
    seen = collections.defaultdict(set)
    for l in open(linkfile, encoding='utf-8'):
        f, k, v = l.rstrip('\n').split('\t')
        o, i = k.rsplit(':', 1)
        seen[f.lower(), o, int(i, 16)] = {(a, int(b, 16)) for a, b in (x.rsplit(':', 1) for x in v.split('|') if x)}
    os.makedirs(out, exist_ok=True)
    problems, done = collections.Counter(), []
    for n, kind, *_ in order:
        if kind not in ('dev', 'personal'): continue
        p = Plugin(f'{data}/{n}'); p.path = f'{data}/{n}'
        new = relink(p, seen, ids, merged, tools, problems)
        if new:
            open(f'{out}/{n}', 'wb').write(new); done.append(n)
    json.dump({'relinked': done, 'problems': problems}, open(f'{out}/relink.json', 'w'), indent=1)
    print('relinked', len(done), ' '.join(done))
    for key, c in problems.most_common(20): print(c, key)
    return bool(problems)

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
