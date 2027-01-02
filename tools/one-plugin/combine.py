"""Combine our plugins into one.

    python combine.py <plugin folder> <links.tsv> <ids.json> <output folder>

<plugin folder> holds copies of the live plugins, loadorder.txt and order.tsv (name, kind, md5 of each in load order). Plugins of kind
"real" are combined; "other" are outside plugins that win over some of our records today. <links.tsv> is the
output of links-dump (Mutagen) for both. Writes IronMan.esp, ids.tsv and report.json. Changes nothing else.
"""
import sys, os, json, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gun-merge'))
from esp import Plugin, pack_fields
import links

NAME = 'IronMan.esp'
KEEP_IDS = ('ironmanguns.esp', 'ironmanarmor.esp', 'ironmanvisuals.esp')   # their numbers don't overlap, and text lists name them
FIRST_BLOCK = 0xA00                   # guns start at 001, armor uses 200-3FF, visuals 400 up
# Where links.py has no layout: every number in these fields that Mutagen also reports as a link is one.
BY_MUTAGEN = set('''CELL:XCRI CELL:XPRI CELL:RVIS CELL:XGDR CELL:MHDT REFR:XMSP REFR:XESP REFR:XLYR REFR:XRFG REFR:XLRT
RACE:TTEC RACE:RBPC RACE:DATA RACE:UNWP RACE:CNAM RACE:NAM2 RACE:RPRM RACE:RPRF NAVM:NVNM NAVI:NVMI LAND:ATXT LAND:BTXT
BPTD:BPND BPTD:JNAM BPTD:CNAM BPTD:INAM SMQN:NNAM SMQN:PNAM SMQN:SNAM NPC_:NTRM NPC_:CS2D NPC_:ATKD NPC_:ATKS
LTEX:GNAM LTEX:TNAM LTEX:MNAM QUST:ALRT QUST:ALFL QUST:ALLA QUST:XNAM QUST:ALDI COLL:CNAM PACK:PTDA PACK:PKCU PACK:PLDT
CELL:XILW QUST:ALFV REFR:XATR HDPT:HNAM HDPT:RNAM HDPT:TNAM SCOL:ONAM REGN:WNAM REGN:RDSA REGN:RDMO REGN:RDWT SOUN:SDSC RFCT:DATA ASPC:SNAM ASPC:RDAT ASPC:BNAM CLMT:WLST'''.split())
# Mutagen 0.55 can't read the darkness plugin's weathers: their link fields, and how many links each holds at the start
WEATHER = {'IMSP': 8, 'WGDR': 8, 'HNAM': 8, 'MNAM': 1, 'NNAM': 1, 'TNAM': 1, 'GNAM': 1, 'SNAM': 1, 'UNAM': 4}
TOP = '''GMST SOUN SPGD NOTE KYWD LCRT AACT TRNS TXST GLOB DMGT CLAS FACT HDPT RACE ASPC MGEF LTEX ENCH SPEL ACTI TACT ARMO BOOK CONT DOOR LIGH MISC STAT SCOL MSTT GRAS TREE FLOR FURN WEAP AMMO NPC_ LVLN KEYM ALCH IDLM COBJ PROJ HAZD BNDS TERM LVLI WTHR CLMT RFCT REGN NAVI CELL WRLD DIAL QUST IDLE PACK CSTY LSCR ANIO WATR EFSH EXPL DEBR IMGS IMAD FLST PERK BPTD ADDN AVIF CAMS CPTH VTYP MATT IPCT IPDS ARMA ECZN LCTN MESG DOBJ DFOB LGTM MUSC FSTP FSTS SMBN SMQN SMEN DLBR MUST DLVW EQUP RELA SCEN ASTP OTFT ARTO MATO MOVT SNDR DUAL SNCT SOPM COLL CLFM REVB PKIN RFGP AMDL LAYR COOC OMOD MSWP ZOOM INNR KSSM AECH SCCO AORU SCSN STAG NOCM LENS LSPR GDRY OVIS'''.split()
LABEL_IS_FORM = (1, 6, 7, 8, 9, 10)
NOTHING = ('', 0)

def main():
    data, linkfile, idfile, out = sys.argv[1:]
    order = [l.rstrip('\n').split('\t') for l in open(f'{data}/order.tsv', encoding='utf-8')]
    plugins = {n.lower(): Plugin(f'{data}/{n}') for n, kind, *_ in order if kind in ('real', 'other')}
    names = {n.lower(): n for n, *_ in order}
    real = [n.lower() for n, kind, *_ in order if kind == 'real']
    lines = open(f'{data}/loadorder.txt', encoding='utf-8-sig').read().splitlines()
    pos = {n.strip().lower(): i for i, n in enumerate(x for x in lines if x.strip() and not x.startswith('#'))}
    seen = collections.defaultdict(set)
    for l in open(linkfile, encoding='utf-8'):
        f, k, v = l.rstrip('\n').split('\t')
        o, i = k.rsplit(':', 1)
        seen[f.lower(), o, int(i, 16)] = {(a, int(b, 16)) for a, b in (x.rsplit(':', 1) for x in v.split('|') if x)}

    # the record that wins today, for every record one of ours holds
    win, paths, overlap = {}, {}, collections.Counter()
    tools = {n.lower() for n, kind, *_ in order if kind in ('dev', 'personal')}
    for n in sorted(plugins, key=pos.get):
        p = plugins[n]
        for r in p.recs:
            k = p.owner(r.fid)
            if k[0] in tools:              # one of ours edits a test plugin's room: that stays with the test plugins
                overlap[f'left for the test plugins {n} {r.sig.decode()}'] += 1; continue
            if n in real:
                if k in win: overlap[r.sig.decode()] += 1
            elif k not in win: continue
            else: overlap['outside wins ' + n + ' ' + r.sig.decode()] += 1
            win[k] = (n, r)

    ids = json.load(open(idfile)) if os.path.exists(idfile) else {}
    new = {}
    for k in sorted(win):
        if k[0] not in real: continue
        if k[0] in KEEP_IDS: new[k] = k[1]; continue
        b = f'{k[0]}|{k[1] >> 12:X}'
        if b not in ids: ids[b] = max(ids.values(), default=FIRST_BLOCK - 1) + 1
        new[k] = ids[b] << 12 | k[1] & 0xfff
    assert len(set(new.values())) == len(new), 'two records got one number'
    to = lambda q: (NAME.lower(), new[q]) if q in new else q

    used, report = set(), collections.defaultdict(collections.Counter)
    taken = set(new.values())
    def resolve(n, r):
        """Fields of a record, and where each link in them goes: (offset, target)."""
        p = plugins[n]; sig = r.sig.decode(); k = p.owner(r.fid); mine = seen.get((n, *k), set()); got = []; found = set()
        for a, v in r.fields():
            f = a.decode('latin1'); at = {}
            if f'{sig}:{f}' in BY_MUTAGEN:
                i = 0
                while i <= len(v) - 4:
                    u = struct.unpack_from('<I', v, i)[0]
                    if u and u >> 24 <= len(p.masters) and (p.owner(u) in mine):
                        at[i] = p.owner(u); i += 4
                    else: i += 1
            if sig == 'WTHR':
                for i in range(min(WEATHER.get(f, 0), len(v) // 4)):
                    u = struct.unpack_from('<I', v, i * 4)[0]
                    if u: at[i * 4] = p.owner(u)
            try: offs = links.offsets(sig, f, v)
            except Exception as e:
                report['unreadable field'][f'{sig} {f} {n}'] += 1; offs = []
            for o in offs:
                u = struct.unpack_from('<I', v, o)[0]
                if not u: continue
                q = p.owner(u)          # an index past the masters means the plugin's own, as the game reads it
                if f in links.MAYBE and q not in mine and q not in win: continue
                at[o] = q
            found |= set(at.values())
            for o, q in list(at.items()):
                if q[0] in real and q not in win:               # a link to a record that isn't there
                    if f in links.MAYBE:                         # may be a plain number: only a link to itself moves over
                        if struct.unpack_from('<I', v, o)[0] >> 24 == len(p.masters) and q[1] not in taken: at[o] = (NAME.lower(), q[1])
                        else: del at[o]
                        continue
                    report['link to a missing record'][f'{n} {sig} {f} {q[0]} {q[1]:06X}'] += 1
                    at[o] = (NAME.lower(), q[1]) if q[0] in KEEP_IDS else NOTHING
            got.append((a, v, [(o, to(q)) for o, q in at.items()]))
        for q in mine - found - {k}: report['link Mutagen sees and we miss'][f'{sig} {n}'] += 1
        return got

    recs = {}
    for k, (n, r) in win.items():
        got = resolve(n, r)
        recs[to(k)] = (n, r, got)
        used.update(q[0] for _, _, L in got for _, q in L if q != NOTHING)
        used.add(to(k)[0])

    # the group tree
    def group_path(n, r, k):
        p = plugins[n]; path = []
        for label, typ in r.path:
            if typ in LABEL_IS_FORM:
                q = to(p.owner(label)); used.add(q[0]); path.append((typ, q))
            elif typ in (2, 3) and k[0] == NAME.lower():       # interior cell blocks follow the number
                path.append((typ, k[1] % 10 if typ == 2 else k[1] // 10 % 10))
            else: path.append((typ, label))
        return tuple(path)
    tree = lambda: {'recs': {}, 'groups': {}}
    root = tree()
    for k, (n, r, got) in recs.items():
        node = root
        for g in group_path(n, r, k): node = node['groups'].setdefault(g, tree())
        node['recs'][k] = (r, got)

    base = ['fallout4.esm', 'dlcrobot.esm', 'dlcworkshop01.esm', 'dlccoast.esm', 'dlcworkshop02.esm', 'dlcworkshop03.esm', 'dlcnukaworld.esm']
    others = used - {NAME.lower()} - set(base)
    assert not others - set(pos), f'not in the load order: {others - set(pos)}'
    masters = [m for m in base if m in used] + sorted(others, key=pos.get)
    assert len(masters) <= 253, len(masters)
    idx = {m: i for i, m in enumerate(masters)}; idx[NAME.lower()] = len(masters)
    fid = lambda q: 0 if q == NOTHING else idx[q[0]] << 24 | q[1]
    count = 0

    def record(k, r, got):
        nonlocal count
        fs = []
        for a, v, L in got:
            b = bytearray(v)
            for o, q in L: struct.pack_into('<I', b, o, fid(q))
            fs.append((a, bytes(b)))
        d = pack_fields(fs); count += 1
        return struct.pack('<4sIIIQ', r.sig, len(d), r.flags & ~0x40000, fid(k), r.vc) + d

    def group(typ, label, body):
        nonlocal count
        count += 1
        if typ in LABEL_IS_FORM: label = fid(label)
        return struct.pack('<4sIIIII', b'GRUP', len(body) + 24, label, typ, 0, 0) + body

    def write(node):
        o, done = b'', set()
        def child(g):
            done.add(g); return group(g[0], g[1], write(node['groups'][g]))
        for k in sorted(node['recs'], key=lambda q: fid(q)):
            r, got = node['recs'][k]
            o += record(k, r, got)
            for g in sorted((g for g in node['groups'] if g[1] == k and g[0] in (1, 6, 7)), key=lambda g: g[0]): o += child(g)
        for g in sorted(node['groups'], key=lambda g: (g[0], fid(g[1]) if g[0] in LABEL_IS_FORM else g[1])):
            if g in done: continue
            if g[0] in (1, 6, 7): report['child group without its record'][str(g)] += 1
            o += child(g)
        return o

    body = b''
    tops = {struct.pack('<I', g[1]).decode('latin1'): g for g in root['groups'] if g[0] == 0}
    assert not set(tops) - set(TOP), set(tops) - set(TOP)
    assert not root['recs']
    for sig in TOP:
        if sig in tops: body += group(0, tops[sig][1], write(root['groups'][tops[sig]]))

    title = lambda m: names.get(m) or {'fallout4.esm': 'Fallout4.esm', 'dlcrobot.esm': 'DLCRobot.esm', 'dlccoast.esm': 'DLCCoast.esm', 'dlcnukaworld.esm': 'DLCNukaWorld.esm', 'dlcworkshop01.esm': 'DLCworkshop01.esm', 'dlcworkshop02.esm': 'DLCworkshop02.esm', 'dlcworkshop03.esm': 'DLCworkshop03.esm'}.get(m) or next(x for p in plugins.values() for x in p.masters if x.lower() == m)
    top = max(new.values()) + 1
    fs = [(b'HEDR', struct.pack('<fII', 1.0, count, top)), (b'CNAM', b'Iron Man\0')]
    for m in masters: fs += [(b'MAST', title(m).encode('cp1252') + b'\0'), (b'DATA', bytes(8))]
    d = pack_fields(fs)
    os.makedirs(out, exist_ok=True)
    open(f'{out}/{NAME}', 'wb').write(struct.pack('<4sIIIIHH', b'TES4', len(d), 0, 0, 0, 131, 0) + d + body)
    json.dump(ids, open(idfile, 'w', newline='\n'), indent=0, sort_keys=True)
    with open(f'{out}/ids.tsv', 'w', encoding='utf-8') as f:
        f.write('plugin\told\tnew\n')
        for k in sorted(new): f.write(f'{names[k[0]]}\t{k[1]:06X}\t{new[k]:06X}\n')
    rep = dict(report, records=len(recs), masters=[title(m) for m in masters], overlap=overlap)
    json.dump(rep, open(f'{out}/report.json', 'w'), indent=1)
    print('records', len(recs), 'masters', len(masters), 'bytes', os.path.getsize(f'{out}/{NAME}'))
    for key, c in report.items(): print(key, sum(c.values()), c.most_common(12))
    print({a: b for a, b in overlap.items() if a.startswith(('outside', 'left'))})

if __name__ == '__main__': main()
