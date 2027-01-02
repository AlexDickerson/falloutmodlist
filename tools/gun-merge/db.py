"""All active plugins as one set of records, keyed by (plugin that made the record, object number)."""
import os, json, struct, collections
from esp import Plugin
from links import offsets, MAYBE

BASE = {'fallout4.esm', 'dlcrobot.esm', 'dlcworkshop01.esm', 'dlccoast.esm', 'dlcworkshop02.esm', 'dlcworkshop03.esm', 'dlcnukaworld.esm'}

def is_dev(mod): return '(dev only)' in mod or '(personal)' in mod

class DB:
    def __init__(s, snap, prof, survey):
        rows = {r['plugin'].lower(): r for r in json.load(open(survey))}
        files = {f.lower(): f for f in os.listdir(snap)}
        order = [l.strip().lower() for l in open(f'{prof}/loadorder.txt', encoding='utf-8-sig') if l[:1] not in '#\n']
        s.order = [o for o in order if o in rows]
        assert len(s.order) == len(rows), set(rows) - set(s.order)
        s.p = {n: Plugin(f'{snap}/{files[n]}', rows[n]['plugin']) for n in s.order}
        s.order.sort(key=lambda n: not (s.p[n].flags & 1 or n.endswith(('.esm', '.esl'))))   # the game loads masters first
        s.pos = {n: i for i, n in enumerate(s.order)}
        s.mod = {n: rows[n]['mod'] for n in s.order}
        s.dev = {n for n in s.order if is_dev(s.mod[n])}
        s.ver = collections.defaultdict(list)                   # key -> [(plugin, record)] in load order
        for n in s.order:
            p = s.p[n]
            for r in p.recs: s.ver[p.owner(r.fid)].append((n, r))
        s.cache, s.broken = {}, set()
    def win(s, key, dev=False):
        for n, r in reversed(s.ver.get(key, ())):
            if dev or n not in s.dev: return n, r
        return None
    def links(s, n, r):
        """[(field number, field, offset, key)] of one version of a record; null links left out."""
        c = s.cache.get(id(r))
        if c is None:
            p, c = s.p[n], []
            for i, (k, v) in enumerate(r.fields()):
                c += [(i, k.decode('latin1'), o, q) for o, q in s.field(p, r.sig.decode(), k.decode('latin1'), v)]
            s.cache[id(r)] = c
        return c
    def field(s, p, sig, f, v):
        """[(offset, key)] of the links in one field of plugin p."""
        out = []
        for o in offsets(sig, f, v):
            x = struct.unpack_from('<I', v, o)[0]
            if x in (0, 0xffffffff): continue
            if x >> 24 > len(p.masters) and p.owner(x) not in s.ver:     # too high a number means the plugin itself
                if f not in MAYBE: s.broken.add((p.name, sig, f, f'{x:08X}'))
                continue
            q = p.owner(x)
            if q not in s.ver and q[0] not in BASE:
                if f in MAYBE: continue
                s.broken.add((p.name, sig, f, f'{x:08X}'))
            out.append((o, q))
        return out
    def edid(s, key):
        w = s.ver.get(key)
        return w[0][1].edid if w else ''
