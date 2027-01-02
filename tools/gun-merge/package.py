"""Everything a trial profile needs on top of the current list.

    python package.py <plugin snapshot> <profile> <survey.json> <ids.json> <build folder> <out> <stub plugin,...> <gun plugin> ...

Writes the merged and changed plugins, empty plugins that only load the archives of the same name, a box with the guns
for the test room, and the plugin lists of the trial profile. <out> must not exist yet.
"""
import sys, os, json, struct, shutil, collections
from db import DB
from build import Build, NAME
from esp import fields, pack_fields
BOX = 'GearTestMergedGuns.esp'
RANGE = ('fallout4.esm', 0x9bd2a)
REVIEW = b'SetDressing\\FirstAidHanging\\FirstAidKitHanging_Pharm.nif\0'

def group(label, kind, body): return struct.pack('<4sI4sIII', b'GRUP', len(body) + 24, label if isinstance(label, bytes) else struct.pack('<I', label), kind, 0, 0) + body
def rec(sig, fid, fs, flags=0):
    d = pack_fields(fs); return struct.pack('<4sIIIIHH', sig, len(d), flags, fid, 0, 131, 0) + d

def box(b, d):
    """The guns, 500 rounds each and two loose attachments per slot, in a box on the test room wall."""
    items = []
    for k in b.roots:
        n, r = d.win(k); items.append((k, 1))
        items += [(q, 500) for _, f, o, q in d.links(n, r) if f == 'DNAM' and o == 0]
        slots = collections.Counter()
        for part in b.fit[k]:
            m, o = d.win(part); L = d.links(m, o); slot = next((q for _, f, at, q in L if f == 'DATA' and at == 16), None)
            loose = [q for _, f, _, q in L if f == 'LNAM' and d.win(q)]
            if part[0] in b.sel.guns and loose and slots[slot] < 2: slots[slot] += 1; items.append((loose[0], 1))
    items = list(dict.fromkeys(items)); seen = set(); items = [x for x in items if not (x[0] in seen or seen.add(x[0]))]
    cn, cell = d.win(RANGE, True); cf = b.clean(cn, cell, cell.fields(), False)
    need = {NAME.lower() if k in b.keep else k[0] for k, _ in items} | {q[0] for _, _, L in cf for o, q in L} | {'fallout4.esm'}
    ms = b.order_masters(need); idx = {m: i for i, m in enumerate(ms)}; me = len(ms) << 24
    cont = [(b'EDID', b'GearTestMergedGuns_Box\0'), (b'OBND', bytes.fromhex('efff0000e3ff120010000300')), (b'FULL', b'Merged gun trial\0'), (b'MODL', REVIEW), (b'COCT', struct.pack('<I', len(items)))]
    cont += [(b'CNTO', struct.pack('<Ii', b.fid(k, idx), c)) for k, c in items] + [(b'DATA', b'\x02' + bytes(4))]
    data = b.emit(cf, idx); cells = struct.pack('<4sIIIQ', b'CELL', len(data), cell.flags & ~0x40000, RANGE[1], cell.vc) + data
    ref = rec(b'REFR', me | 0x801, [(b'NAME', struct.pack('<I', me | 0x800)), (b'DATA', struct.pack('<6f', 234, -320, 110, 0, 0, 3.1415))])
    cells += group(RANGE[1], 6, group(RANGE[1], 9, ref))
    path = [p for p in cell.path if p[1] in (2, 3)]
    body = group(b'CONT', 0, rec(b'CONT', me | 0x800, cont)) + group(b'CELL', 0, group(path[0][0], 2, group(path[1][0], 3, cells)))
    return b.header([b.title(m) for m in ms], 9, 0x802, 0x200) + body, len(items)

def main():
    snap, prof, survey, idfile, built, out, stubs, *guns = sys.argv[1:]
    d = DB(snap, prof, survey); b = Build(d, [g.lower() for g in guns], json.load(open(idfile))); rep = json.load(open(f'{built}/report.json'))
    b.merged(); os.makedirs(out)
    for f in os.listdir(built):
        if f.lower().endswith('.esp'): shutil.copyfile(f'{built}/{f}', f'{out}/{f}')
    stubs = [s for s in stubs.split(',') if s]
    for s in stubs: open(f'{out}/{d.p[s.lower()].name}', 'wb').write(b.header(['Fallout4.esm'], 0, 0x800, 0x200))
    x, n = box(b, d); open(f'{out}/{BOX}', 'wb').write(x); print('box', n, 'items')
    off = {g.lower() for g in guns} - {s.lower() for s in stubs} | set(rep['empty'])
    for name in ('plugins.txt', 'loadorder.txt'):
        t = open(f'{prof}/{name}', encoding='utf-8-sig').read().splitlines(); star = name == 'plugins.txt'
        key = lambda l: l.lstrip('*').strip().lower()
        up = [l for l in t if key(l) in rep['move_up']]; t = [l for l in t if key(l) not in rep['move_up'] and key(l) not in off]
        at = [key(l) for l in t].index(rep['before']); pre = '*' if star else ''
        t[at:at] = up + [pre + NAME]; t.append(pre + BOX)
        open(f'{out}/_{name}', 'w', encoding='utf-8', newline='\r\n').write('\n'.join(t) + '\n')
    print('off', sorted(off), '| archive loaders', stubs)
if __name__ == '__main__': main()
