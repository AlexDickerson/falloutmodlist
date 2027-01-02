"""Check IronMan.esp against the plugins it was made from, using Mutagen's reading of both.

    python verify.py <links.tsv of the sources> <links.tsv of IronMan.esp> <ids.tsv> <plugin folder> <IronMan.esp>

For every record: it is there under its new number, has the same fields apart from link numbers, and links to the
same records. A CELL or WRLD is compared by its own fields only, because Mutagen counts its children's links too.
"""
import sys, struct, collections, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gun-merge'))
from esp import Plugin

def links_of(path):
    out = {}
    for l in open(path, encoding='utf-8'):
        f, k, v = l.rstrip('\n').split('\t'); o, i = k.rsplit(':', 1)
        out[f.lower(), o, int(i, 16)] = {(a, int(b, 16)) for a, b in (x.rsplit(':', 1) for x in v.split('|') if x)}
    return out

def main():
    before, after, idfile, data, combined = sys.argv[1:]; merged = Plugin(combined)
    order = [l.rstrip('\n').split('\t') for l in open(f'{data}/order.tsv', encoding='utf-8')]
    plugins = {n.lower(): Plugin(f'{data}/{n}') for n, kind, *_ in order if kind in ('real', 'other')}
    ids = {}
    for l in open(idfile, encoding='utf-8').read().splitlines()[1:]:
        p, a, b = l.split('\t'); ids[p.lower(), int(a, 16)] = ('ironman.esp', int(b, 16))
    to = lambda q: ids.get(q, q)
    A, B = links_of(before), links_of(after)
    win = {}
    tools = {n.lower() for n, kind, *_ in order if kind in ('dev', 'personal')}
    for n, kind, *_ in order:
        if n.lower() not in plugins: continue
        for r in plugins[n.lower()].recs:
            k = plugins[n.lower()].owner(r.fid)
            if k[0] not in tools and (kind == 'real' or k in win): win[k] = (n.lower(), r)
    got = {merged.owner(r.fid): r for r in merged.recs}
    bad = collections.defaultdict(list)
    if len(got) != len(win): bad['count'].append((len(win), len(got)))
    for k, (n, r) in win.items():
        s = got.get(to(k))
        if not s: bad['missing'].append((n, k)); continue
        x, y = r.fields(), s.fields()
        if [(a, len(v)) for a, v in x] != [(a, len(v)) for a, v in y]: bad['fields differ'].append((n, k)); continue
        for (a, v), (_, w) in zip(x, y):
            i = 0
            while i < len(v):
                if v[i] == w[i]: i += 1; continue
                for at in range(max(0, i - 3), min(i, len(v) - 4) + 1):
                    u, z = struct.unpack_from('<I', v, at)[0], struct.unpack_from('<I', w, at)[0]
                    if to(plugins[n].owner(u)) == merged.owner(z): i = at + 4; break
                else: bad[f'bytes differ {r.sig.decode()} {a.decode()}'].append((n, k, i)); break
        if r.sig in (b'CELL', b'WRLD'): continue
        was, now = A.get((n, *k)), B.get(('ironman.esp', *to(k)))
        if was is None or now is None: bad['not read by Mutagen ' + r.sig.decode()].append((n, k)); continue
        if {to(q) for q in was} != now:
            bad['links differ ' + r.sig.decode()].append((n, k, sorted({to(q) for q in was} - now)[:3], sorted(now - {to(q) for q in was})[:3]))
    for key, v in sorted(bad.items()): print(len(v), key, v[:2])
    print('checked', len(win), 'records')

if __name__ == '__main__': main()
