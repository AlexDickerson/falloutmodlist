"""Text lists that name guns by plugin and number.

    python lists.py gather <MO2 folder> <profile folder> <merge folder> <out>    copies the files in use that name a merged mod, and lists scripts and DLLs that do
    python lists.py remap <gathered folder> <merge folder> <out>                 writes them with the new numbers

<merge folder> holds build.py's ids.tsv. Nothing in the MO2 folder is changed.
"""
import sys, os, re, csv, json, struct, zlib, collections
from pathlib import Path
NAME = 'IronManGuns.esp'
TEXT = {'.txt', '.ini', '.json', '.js', '.toml', '.xml', '.cfg', '.csv', '.html'}
CODE = {'.pex', '.dll', '.swf'}
SKIP = {'meshes', 'textures', 'sound', 'materials', 'music', 'video', 'vis', 'lodsettings', 'fomod'}

def load(merge):
    ids, rows = {}, list(csv.DictReader(open(Path(merge) / 'ids.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE))
    for r in rows: ids[r['plugin'].lower(), int(r['old'], 16)] = r
    rep = json.load(open(Path(merge) / 'report.json')); guns = {g.lower() for g in rep['guns'] + rep['empty']}
    return ids, guns, rows

def moved(ids): return {p for p, _ in ids}       # the gun mods, and plugins of ours of which a few records moved

def mention(names): return re.compile('(?<![A-Za-z0-9_])(' + '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) + ')', re.I)

def ba2(path):
    with open(path, 'rb') as h:
        magic, _, kind, count, at = struct.unpack('<4sI4sIQ', h.read(24))
        if magic != b'BTDX' or kind != b'GNRL': return
        h.seek(at); names = [h.read(struct.unpack('<H', h.read(2))[0]).decode('latin1').replace('\\', '/') for _ in range(count)]
        for i, n in enumerate(names):
            if Path(n).suffix.lower() not in TEXT | CODE: continue
            h.seek(24 + 36*i + 16); off, packed, size = struct.unpack('<QII', h.read(16)); h.seek(off)
            raw = h.read(packed or size); yield n, zlib.decompress(raw) if packed else raw

def may_name(b):                # every name ends in .es?: a quick test before the slow one over all names
    low = b.lower(); return b'.es' in low or b'.\0e\0s\0' in low

def gather(mo, prof, merge, out):
    ids, guns, rows = load(merge); named = guns | moved(ids); rx = re.compile(mention(named).pattern.encode('latin1'), re.I); wide = re.compile(b'|'.join(re.escape(g.encode('utf-16-le')) for g in named), re.I)
    mods = [l[1:].strip() for l in open(Path(prof) / 'modlist.txt', encoding='utf-8-sig') if l[0] == '+']
    seen, found, arch = set(), [], []
    own = set()
    roots = [('overwrite', Path(mo) / 'overwrite')] + [(m, Path(mo) / 'mods' / m) for m in mods]
    for mod, root in roots:
        if not root.is_dir(): continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if d != str(root) or x.lower() not in SKIP]
            for f in files:
                p = Path(d) / f; rel = p.relative_to(root).as_posix(); ext = p.suffix.lower()
                if ext == '.ba2':
                    g = [g for g in guns if d == str(root) and (f.lower() == g[:-4] + '.ba2' or f.lower().startswith(g[:-4] + ' - '))]
                    if g: arch.append([mod, rel, p.stat().st_size]); own.update(g)
                    for n, b in ba2(p):
                        if may_name(b) and (rx.search(b) or wide.search(b)): found.append([mod, rel + ':' + n, 'in archive'])
                    continue
                if ext not in TEXT | CODE: continue
                top = rel.lower() not in seen; seen.add(rel.lower()); b = p.read_bytes()
                if not (may_name(b) and (rx.search(b) or wide.search(b))): continue
                found.append([mod, rel, 'in use' if top else 'overridden'])
                if top and ext in TEXT | {'.pex'}:
                    q = Path(out) / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(b)
    (Path(merge) / 'archives.txt').write_text(''.join(g + '\n' for g in sorted(own)), encoding='utf-8')
    with open(Path(out) / '_found.tsv', 'w', encoding='utf-8') as f:
        for r in found + [['ARCHIVE'] + [str(x) for x in a] for a in arch]: f.write('\t'.join(map(str, r)) + '\n'); print(*r, sep=' | ')

def pex(b, ids, guns):
    """A compiled script with its "number, plugin" pairs moved, as in Game.GetFormFromFile. Returns it and what it did."""
    i = 16
    for _ in range(3): i += 2 + struct.unpack_from('<H', b, i)[0]
    start = i; n = struct.unpack_from('<H', b, i)[0]; i += 2; table = []
    for _ in range(n):
        z = struct.unpack_from('<H', b, i)[0]; table.append(b[i+2:i+2+z]); i += 2 + z
    code = bytearray(b[i:]); done = []; lost = []; extra = []
    for s, t in enumerate(table):
        g = t.decode('latin1').lower()
        if g not in guns | moved(ids): continue
        key = b'\x02' + struct.pack('<H', s); at = code.find(key); hits = []; stay = 0
        while at >= 0:
            x = at + 4 if code[at+3:at+4] == b'\3' and at + 8 <= len(code) else at - 4 if at > 4 and code[at-5] == 3 else None        # the number is the next value or the one before
            r = ids.get((g, struct.unpack_from('<I', code, x)[0] & 0xffffff)) if x else None
            if r: struct.pack_into('<I', code, x, int(r['new'], 16)); hits.append(at); done.append((g, r['old'], r['new']))
            else: stay += 1
            if x and not r and g in guns: lost.append((g, f'{struct.unpack_from("<I", code, x)[0]:X}'))
            at = code.find(key, at + 3)
        if hits and not stay: table[s] = NAME.encode()
        elif hits:                                  # some records stay in this plugin: give the moved ones a name of their own
            for at in hits: struct.pack_into('<H', code, at + 1, n + len(extra))
            extra.append(NAME.encode())
    table += extra
    return b[:start] + struct.pack('<H', len(table)) + b''.join(struct.pack('<H', len(t)) + t for t in table) + bytes(code), done, lost

def prune(line, any_):
    """An entry of the encyclopedia's data without the rounds and people that stayed behind."""
    if line.startswith('{"id":'):
        e = json.loads(line.rstrip(',')); keep = lambda xs: [x for x in xs if not (isinstance(x, str) and any_.match(x))]
        for t in e.get('tabs', []): t['forms'] = keep(t['forms'])
        if 'tabs' in e: e['tabs'] = [t for t in e['tabs'] if t['forms']]
        if 'forms' in e: e['forms'] = keep(e['forms'])
        return json.dumps(e, separators=(',', ':'), ensure_ascii=False) + ',' * line.endswith(',')
    return re.sub('"' + any_.pattern + r'":\{[^{}]*\},?', '', line, flags=re.I)       # "kills": plugin by plugin

def remap(src, merge, out):
    ids, guns, rows = load(merge); any_ = mention(guns)
    link = re.compile(mention(guns | moved(ids)).pattern + r'([|:])(0x)?([0-9A-F]{1,8})(?![0-9A-Za-z])', re.I)
    star = re.compile('^' + any_.pattern + r'\|\*\|(.*)$', re.I)
    odd = []; done = {}
    for p in sorted(Path(src).rglob('*')):
        if not p.is_file() or p.name == '_found.tsv': continue
        rel = p.relative_to(src).as_posix(); b = p.read_bytes()
        if p.suffix == '.pex':
            b, a, z = pex(b, ids, guns); done[rel] = {'remapped': len(a)}; odd += [(rel, '', 'left behind', x) for x in z]
            q = Path(out) / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(b); continue
        enc = 'utf-8' if b.decode('utf-8', 'ignore').encode() == b else 'cp1252'
        t = b.decode(enc); nl = '\r\n' if '\r\n' in t else '\n'; res = []; c = collections.Counter()
        for n, line in enumerate(t.split(nl), 1):
            m = star.match(line)
            if m:
                new = [f'{NAME}|{b:X}000-{b:X}FFF|{m[2]}' for b in sorted({int(r['new'], 16) >> 12 for r in rows if r['plugin'].lower() == m[1].lower()})]
                res += new; c['lines per block'] += len(new); continue
            lost = []
            def sub(m):
                r = ids.get((m[1].lower(), int(m[4], 16) & 0xffffff))
                if not r:
                    if m[1].lower() in guns: lost.append(m[0])
                    return m[0]
                c['remapped'] += 1; return NAME + m[2] + (m[3] or '') + r['new'].rjust(len(m[4]), '0')
            new = link.sub(sub, line)
            if lost and p.suffix.lower() == '.txt' and not line.lstrip().startswith('#'):
                c['left behind, line dropped'] += 1; odd.append((rel, n, 'dropped', line[:160])); continue
            if any_.search(new) and p.name == 'codexdata.js': new = prune(new, any_); c['left behind, taken out'] += 1; lost = []
            if any_.search(new) and p.suffix == '.json': new = re.sub(r',\s*"' + any_.pattern + r'\|[0-9A-F]+"', '', new, flags=re.I); lost = []
            if lost or any_.search(new): odd.append((rel, n, 'NOT HANDLED' if not line.lstrip().startswith(('#', ';')) else 'comment', line[:160]))
            res.append(new)
        q = Path(out) / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(nl.join(res).encode(enc)); done[rel] = dict(c)
    for k, v in done.items(): print(k, v)
    for o in odd: print(*o, sep=' | ')

if __name__ == '__main__': {'gather': gather, 'remap': remap}[sys.argv[1]](*sys.argv[2:])
