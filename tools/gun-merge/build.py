"""Merge gun mods into one plugin and point every other plugin at it.

    python build.py <plugin snapshot> <profile> <survey.json> <ids.json> <output folder> <gun plugin> ...

Writes the merged plugin, changed copies of the plugins that used the guns, ids.tsv (old and new numbers), and
report.json. Changes nothing else. ids.json keeps the numbers the same from one build to the next.
"""
import sys, os, json, struct, collections
from esp import Plugin, fields, pack_fields
from db import DB, BASE
from select_records import Select
import names
from kind import ARMOR, NAME, FIRST_BLOCK

BANNED = set('QUST DIAL INFO SCEN DLBR NOTE BOOK TERM CELL WRLD REFR ACHR LAND NAVM NAVI LVLI LVLN NPC_ OTFT CONT PERK SPEL ENCH MGEF GLOB MESG FACT'.split()) - ({'ENCH', 'MGEF', 'SPEL', 'GLOB', 'QUST'} if ARMOR else set())      # armor: only what belongs to kind.FUNCTIONS
NEVER = struct.pack('<B3xfHHIIIIi', 0x80, 0, 77, 0, 0, 0, 0, 0, -1)     # a random number below zero
# Types whose links are all known to links.py, so a plugin holding them can be renumbered.
KNOWN = set('''TES4 GMST WEAP OMOD COBJ MISC AMMO PROJ EXPL KYWD MSWP SNDR SNCT SOPM KSSM RACE IDLE ZOOM AMDL IMAD INNR ARMO ARMA LVLI LVLN FLST CONT
NPC_ OTFT ENCH MGEF SPEL PERK GLOB STAT LIGH TRNS IPDS IPCT HAZD AVIF DMGT QUST ACTI REFR ACHR CELL WRLD STAG EFSH MSTT TXST ADDN ALCH MESG FACT CLFM FSTS FSTP ARTO BPTD'''.split())
ORDER = 'KYWD TXST GLOB DMGT MISC COBJ STAT MSTT ANIO WEAP AMMO IDLE PROJ HAZD RACE SOPM SNDR SNCT EXPL DEBR IMGS IMAD IPCT IPDS ARTO LIGH EFSH ADDN COLL CLFM LENS RFCT SPGD MATT KSSM AMDL ZOOM OMOD MSWP TRNS STAG GDRY INNR LVLI'.split()
if ARMOR: ORDER = ORDER[:ORDER.index('MISC')] + 'MGEF ENCH SPEL QUST FSTP FSTS ARMA ARMO'.split() + ORDER[ORDER.index('MISC'):]
u32 = lambda d, i: struct.unpack_from('<I', d, i)[0]

def text(b): return b.rstrip(b'\0')

class Build:
    def __init__(s, d, guns, ids):
        s.d, s.sel, s.ids = d, Select(d, guns), ids
        s.report = collections.defaultdict(list)
        s.roots = s.sel.roots()
        s.fit = {k: s.sel.gun(k) for k in s.roots}
        if ARMOR:
            for k in sorted(s.sel.used): s.sel.add(k, 'our own plugins')
        s.sel.game_gear()
        s.sel.surroundings()
        s.keep = s.sel.keep
        for k in sorted(s.keep): s.number(k)
    def number(s, k):
        """New object number: a block of 4096 per source, last three digits unchanged."""
        b = f'{k[0]}|{k[1] >> 12:X}'
        if b not in s.ids: s.ids[b] = max(s.ids.values(), default=FIRST_BLOCK - 1) + 1
        return s.ids[b] << 12 | k[1] & 0xfff
    def live(s, q):
        """For a naming rule: does a piece or part that came over carry this keyword? None for a keyword of the game."""
        if not hasattr(s, 'carried'):
            s.carried = {x for k, (n, r) in s.keep.items() if r.sig in (b'ARMO', b'OMOD') for _, f, o, x in s.d.links(n, r) if f in ('KWDA', 'DATA')}
        return q in s.keep and q in s.carried if s.sel.depends(q[0]) else None
    # --- where a link goes
    def gone(s, q):
        """A link into a merged mod that has nothing to land on."""
        return q not in s.keep and (q[0] in s.sel.guns)
    def order_masters(s, used):
        rest = [n for n in used if n not in BASE and n != NAME.lower()]
        base = ['fallout4.esm', 'dlcrobot.esm', 'dlcworkshop01.esm', 'dlccoast.esm', 'dlcworkshop02.esm', 'dlcworkshop03.esm', 'dlcnukaworld.esm']
        pos = dict(s.d.pos); out = [b for b in base if b in used or b == 'fallout4.esm'] + sorted(rest, key=lambda n: pos[n])
        if NAME.lower() in used:
            dep = [i for i, n in enumerate(out) if n not in BASE and s.sel.depends(n)]
            out.insert(dep[0] if dep else len(out), NAME.lower())
        return out
    def fid(s, q, idx):
        if q in s.keep: return idx[NAME.lower()] << 24 | s.number(q)
        return idx[q[0]] << 24 | q[1]
    # --- one record
    def clean(s, n, r, fs, merged):
        """Take out links that land on nothing and, in the merged plugin, text and scripts. Returns fields with links as keys."""
        sig = r.sig.decode(); p = s.d.p[n]; out = []; skip = False; me = p.owner(r.fid)
        if merged and ARMOR and sig == 'INNR' and (me[0], r.edid) in names.RULES:
            out, got = names.rule((me[0], r.edid), r.edid, [[k, v, s.d.field(p, sig, k.decode('latin1'), v)] for k, v in fs], s.live)
            s.report['names'].append((me[0], r.edid, got)); return out
        for k, v in fs:
            f = k.decode('latin1')
            if f in ('CIS1', 'CIS2') and skip: continue
            skip = False
            if merged and f == 'VMAD' and p.owner(r.fid) not in s.sel.whole:
                s.report['scripts dropped'].append((r.edid, n)); continue
            if merged and ARMOR and sig == 'ARMO' and f == 'FULL' and not any(x[0] == k for x in out) and names.new_name(me[0], r.edid, text(v).decode('cp1252')):
                v2 = names.new_name(me[0], r.edid, text(v).decode('cp1252')); s.report['renamed'].append((r.edid, text(v).decode('cp1252'), v2)); v = v2.encode('cp1252') + b'\0'
            if merged and f == 'DESC' and text(v):
                first = s.d.ver[p.owner(r.fid)][0][1].get(b'DESC')
                if first is not None and text(first) == text(v):
                    s.report['descriptions blanked'].append((r.edid, text(v).decode('cp1252', 'replace'))); v = b'\0'
            L = s.d.field(p, sig, f, v)
            bad = {o for o, q in L if s.gone(q) or merged and q not in s.keep and s.sel.depends(q[0])}
            if f == 'CTDA':
                if merged and sig == 'SNDR' and bad and s.sel.fate(p, v) is False:          # this sound layer stays silent
                    assert not v[0] & 1 and len(v) == len(NEVER)
                    s.report['conditions never true'].append((n, r.edid)); out.append([k, NEVER, []]); continue
                if bad or merged and any(s.sel.type(q) == 'GLOB' and s.sel.depends(q[0]) for o, q in L): 
                    s.report['conditions dropped'].append((n, r.edid)); skip = True; continue
            elif bad:
                s.report['links dropped'].append((n, sig, f, r.edid, [s.d.edid(q) or str(q) for o, q in L if o in bad]))
                v2 = s.drop(sig, f, v, bad)
                if v2 is None: continue
                v = v2
                L = s.d.field(p, sig, f, v)
            out.append([k, v, L])
        # counts that go with a list
        def count(name, what, fmt='<I', div=0):
            c = [x for x in out if x[0] == name]
            m = sum(len(x[1]) // div if div else 1 for x in out if x[0] == what)
            if c: c[0][1] = struct.pack(fmt, m)
        for a, b in zip(out, out[1:]):
            if a[0] == b'KSIZ' and b[0] == b'KWDA': a[1] = struct.pack('<I', len(b[1]) // 4)
        if sig == 'WEAP' or sig == 'MISC':                       # the last keyword may have gone
            out = [a for i, a in enumerate(out) if a[0] != b'KSIZ' or out[i+1:i+2] and out[i+1][0] == b'KWDA']
        if sig in ('LVLI', 'LVLN'): count(b'LLCT', b'LVLO', '<B')
        if sig in ('CONT', 'NPC_'): count(b'COCT', b'CNTO')
        if sig == 'NPC_': count(b'PRKZ', b'PRKR')
        if sig == 'COBJ': pass
        return out
    def drop(s, sig, f, v, bad):
        if f in ('KWDA', 'APPR', 'MNAM', 'FNAM', 'STKD') and len(v) >= 4 and sig != 'KSSM':
            w = b''.join(v[i:i+4] for i in range(0, len(v), 4) if i not in bad); return w or None
        if f == 'OBTS' or (sig, f) == ('OMOD', 'DATA'):
            inc, prop = struct.unpack_from('<II', v, 0)
            tail = len(v) - 24*prop; head = tail - 7*inc
            I = [v[head+7*i:head+7*i+7] for i in range(inc) if head+7*i not in bad]
            P = [v[tail+24*i:tail+24*i+24] for i in range(prop) if tail+24*i+12 not in bad]
            if any(o < head for o in bad): raise ValueError(f'{sig} {f}: link in the head lands on nothing')
            return struct.pack('<II', len(I), len(P)) + v[8:head] + b''.join(I) + b''.join(P)
        if f in ('FVPA', 'CVPA', 'PRPS', 'DAMA'):
            return b''.join(v[i:i+8] for i in range(0, len(v), 8) if i not in bad) or None
        if f in ('CNTO', 'LVLO', 'LNAM', 'PRKR') or len(v) == 4: return None
        b = bytearray(v)
        for o in bad: b[o:o+4] = b'\0\0\0\0'
        return bytes(b)
    def emit(s, out, idx):
        fs = []
        for k, v, L in out:
            b = bytearray(v)
            for o, q in L: struct.pack_into('<I', b, o, s.fid(q, idx))
            fs.append((k, bytes(b)))
        return pack_fields(fs)
    def record(s, r, fid, data):
        return struct.pack('<4sIIIQ', r.sig, len(data), r.flags & ~0x40000, fid, r.vc) + data
    def header(s, masters, count, nxt, flags, old=None):
        fs = [(b'HEDR', struct.pack('<fII', 1.0 if old is None else struct.unpack_from('<f', dict(fields(old))[b'HEDR'])[0], count, nxt))]
        keep = [(k, v) for k, v in fields(old)] if old else [(b'CNAM', b'Iron Man\0')]
        fs += [(k, v) for k, v in keep if k in (b'CNAM', b'SNAM', b'TNAM')]
        for m in masters: fs += [(b'MAST', m.encode('cp1252') + b'\0'), (b'DATA', bytes(8))]
        fs += [(k, v) for k, v in keep if k in (b'INTV', b'INCC')]
        assert not any(k == b'SCRN' or k == b'ONAM' and flags & 1 for k, v in keep), 'header field not handled'   # only master files use ONAM
        d = pack_fields(fs)
        return struct.pack('<4sIIIIHH', b'TES4', len(d), flags, 0, 0, 131, 0) + d
    def shifted(s, p, types, moved):
        """Possible links in records of unknown types to masters whose place in the list changes. None means that they can be copied as they are."""
        out = []
        for r in p.recs:
            if r.sig.decode() not in types: continue
            for k, v in r.fields():
                if k in (b'EDID', b'FULL', b'MODL', b'MODT'): continue
                known = {o for o, q in s.d.field(p, r.sig.decode(), k.decode('latin1'), v)}
                out += [(r.edid, k.decode('latin1'), o) for o in range(0, len(v) - 3, 4) if o not in known and v[o+3] in moved and p.owner(u32(v, o)) in s.d.ver]
        return out
    def title(s, n): return NAME if n == NAME.lower() else s.d.p[n].name if n in s.d.p else {'fallout4.esm': 'Fallout4.esm', 'dlcrobot.esm': 'DLCRobot.esm', 'dlccoast.esm': 'DLCCoast.esm', 'dlcnukaworld.esm': 'DLCNukaWorld.esm', 'dlcworkshop01.esm': 'DLCworkshop01.esm', 'dlcworkshop02.esm': 'DLCworkshop02.esm', 'dlcworkshop03.esm': 'DLCworkshop03.esm'}[n]
    def merged(s):
        recs = {}
        for k, (n, r) in (s.keep | s.sel.over).items(): recs[k] = (r, s.clean(n, r, r.fields(), True))
        need = {q[0] for r, out in recs.values() for _, _, L in out for o, q in L if q not in s.keep} | {k[0] for k in s.sel.over}
        bad = {n for n in need if s.sel.depends(n)}
        assert not bad, f'the merged plugin would need {bad}, which need the merged plugin'
        masters = s.order_masters(need); idx = {m: i for i, m in enumerate(masters)}; idx[NAME.lower()] = len(masters)
        by = collections.defaultdict(list)
        for k, (r, out) in recs.items(): by[r.sig.decode()].append((s.fid(k, idx), r, out))
        assert not set(by) & BANNED - {'LVLI'}, set(by) & BANNED
        assert not [k for k in s.keep if s.sel.type(k) == 'LVLI' and k[0] in s.sel.guns], 'an author\'s leveled list'
        assert not set(by) - set(ORDER), set(by) - set(ORDER)
        body = b''; n = 0
        for sig in ORDER:
            if sig not in by: continue
            g = b''.join(s.record(r, f, s.emit(out, idx)) for f, r, out in sorted(by[sig], key=lambda x: x[0]))
            body += struct.pack('<4sI4sIII', b'GRUP', len(g) + 24, sig.encode(), 0, 0, 0) + g; n += len(by[sig]) + 1
        top = max(s.number(k) for k in s.keep) + 1
        s.masters = masters
        return s.header([s.title(m) for m in masters], n, top, 0) + body
    # --- the other plugins
    def rewrite(s, n, path):
        """A copy of another plugin that uses the merged one; None when nothing changes, b'' when nothing is left."""
        p = s.d.p[n]; low = [m.lower() for m in p.masters]
        moved_here = any(k[0] == n for k in s.keep)
        if not moved_here and not any(m in s.sel.guns for m in low) and not any(k[0] in low for k in s.keep): return None
        dev = n in s.d.dev; done = {}; need = set(); dropped = collections.Counter(); exotic = set()
        for r in p.recs:
            k = p.owner(r.fid)
            if k in s.keep and (k[0] == n or not dev): dropped['folded in'] += 1; continue
            if s.gone(k): dropped['left behind'] += 1; continue
            if r.sig.decode() not in KNOWN: exotic.add(r.sig.decode())
            out = s.clean(n, r, r.fields(), False); done[id(r)] = out
            if k in s.keep: need.add(NAME.lower())
            elif k[0] != n: need.add(k[0])
            for _, _, L in out:
                for o, q in L: need.add(NAME.lower() if q in s.keep else q[0])
        need.discard(n)
        if not dropped and NAME.lower() not in need and not any(m in s.sel.guns for m in low): return None
        if not done: return b''
        masters = s.order_masters(need | {m for m in low if m not in s.sel.guns}); idx = {m: i for i, m in enumerate(masters)}; idx[n] = len(masters)
        if exotic:
            hit = s.shifted(p, exotic, [i for i, m in enumerate(low + [n]) if idx.get(m) != i])
            if hit: s.report['not done, unknown record types'].append((n, sorted(exotic), hit)); return None
            s.report['unknown record types whose links stay the same'].append((n, sorted(exotic)))
        b = open(path, 'rb').read(); byoff = {id(r.raw): r for r in p.recs}; it = iter(p.recs); cnt = 0
        def walk(i, end):
            nonlocal cnt
            o = b''
            while i < end:
                size = u32(b, i+4)
                if b[i:i+4] == b'GRUP':
                    lab, typ = struct.unpack_from('<II', b, i+8)
                    g = walk(i+24, i+size)
                    if g:
                        if typ in (1, 6, 7, 8, 9, 10): lab = s.fid(p.owner(lab), idx)
                        o += struct.pack('<4sIII', b'GRUP', len(g) + 24, lab, typ) + b[i+16:i+24] + g; cnt += 1
                    i += size
                else:
                    r = next(it); i += 24 + size
                    if id(r) in done: o += s.record(r, s.fid(p.owner(r.fid), idx), s.emit(done[id(r)], idx)); cnt += 1
            return o
        body = walk(24 + u32(b, 4), len(b))
        h = dict(fields(p.tes4))[b'HEDR']
        s.report['plugins changed'].append((n, dict(dropped), len(done), len(p.masters), len(masters)))
        return s.header([s.title(m) for m in masters], cnt, u32(h, 8), p.flags, p.tes4) + body

def gun_list(a):
    """Gun plugins given by name, or as the name of a text file that lists them."""
    return open(a[0], encoding='utf-8').read().splitlines() if len(a) == 1 and a[0].endswith('.txt') else a

def main():
    snap, prof, survey, idfile, out, *guns = sys.argv[1:]; guns = gun_list(guns)
    d = DB(snap, prof, survey); ids = json.load(open(idfile)) if os.path.exists(idfile) else {}
    b = Build(d, [g.lower() for g in guns], ids); os.makedirs(out, exist_ok=True)
    open(f'{out}/{NAME}', 'wb').write(b.merged())
    files = {f.lower(): f for f in os.listdir(snap)}; empty = []
    for n in d.order:
        if n in b.sel.guns: continue
        x = b.rewrite(n, f'{snap}/{files[n]}')
        if x is None: continue
        if x == b'': empty.append(n); continue
        open(f'{out}/{d.p[n].name}', 'wb').write(x)
    json.dump(ids, open(idfile, 'w', newline='\n'), indent=0, sort_keys=True)
    with open(f'{out}/ids.tsv', 'w', encoding='utf-8') as f:
        f.write('plugin\told\tnew\ttype\teditor ID\n')
        for k in sorted(b.keep): f.write(f'{d.p[k[0]].name}\t{k[1]:06X}\t{b.number(k):06X}\t{b.keep[k][1].sig.decode()}\t{b.keep[k][1].edid}\n')
    first = min((d.pos[n] for n in d.order if n not in b.sel.guns and n not in empty and b.sel.depends(n)), default=None)
    up = [m for m in b.masters if first is not None and m in d.pos and d.pos[m] > first]
    for m in up:
        assert all(d.p[m].owner(r.fid)[0] == m for r in d.p[m].recs), f'{m} has to load earlier but changes other records'
    rep = dict(b.report, overrides=sorted(b.sel.over), whole=sorted(d.edid(k) for k in b.sel.whole if k in b.keep), move_up=up, guns=guns, masters=b.masters, empty=empty, records=len(b.keep), before=d.order[first] if first is not None else None,
               kept=collections.Counter(f'{k[0]} {b.sel.type(k)}' for k in b.keep), had=collections.Counter(f'{k[0]} {b.sel.type(k)}' for k in d.ver if k[0] in b.sel.guns),
               left=[(k[0], f'{k[1]:06X}', b.sel.type(k), d.edid(k)) for k in d.ver if k[0] in b.sel.guns and k not in b.keep])
    json.dump(rep, open(f'{out}/report.json', 'w'), indent=1)
    print('merged', len(b.keep), 'records,', os.path.getsize(f'{out}/{NAME}'), 'bytes, masters', b.masters)
    print('load before', rep['before'], '| move up', up, '| changed', len(b.report['plugins changed']), '| now empty', empty)
    for k in ('scripts dropped', 'descriptions blanked', 'conditions dropped', 'links dropped'): print(k, len(b.report[k]), b.report[k][:6])
    print('links that were broken before', len(d.broken), sorted(d.broken)[:12])
    print('copied as they are', b.report['unknown record types whose links stay the same'])
    print('not done', b.report['not done, unknown record types'])
    for x in b.report['plugins changed']: print(' ', *x)
if __name__ == '__main__': main()
