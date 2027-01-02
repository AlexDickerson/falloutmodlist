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
    guns = {g.lower() for g in json.load(open(Path(merge) / 'report.json'))['guns']}
    return ids, guns, rows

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

def gather(mo, prof, merge, out):
    ids, guns, rows = load(merge); rx = re.compile(mention(guns).pattern.encode('latin1'), re.I); wide = re.compile(b'|'.join(re.escape(g.encode('utf-16-le')) for g in guns), re.I)
    mods = [l[1:].strip() for l in open(Path(prof) / 'modlist.txt', encoding='utf-8-sig') if l[0] == '+']
    seen, found, arch = set(), [], []
    stems = tuple(g[:-4].lower() for g in guns)
    roots = [('overwrite', Path(mo) / 'overwrite')] + [(m, Path(mo) / 'mods' / m) for m in mods]
    for mod, root in roots:
        if not root.is_dir(): continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if d != str(root) or x.lower() not in SKIP]
            for f in files:
                p = Path(d) / f; rel = p.relative_to(root).as_posix(); ext = p.suffix.lower()
                if ext == '.ba2':
                    if f.lower().startswith(stems): arch.append([mod, rel, p.stat().st_size])
                    for n, b in ba2(p):
                        if rx.search(b) or wide.search(b): found.append([mod, rel + ':' + n, 'in archive'])
                    continue
                if ext not in TEXT | CODE: continue
                top = rel.lower() not in seen; seen.add(rel.lower()); b = p.read_bytes()
                if not (rx.search(b) or wide.search(b)): continue
                found.append([mod, rel, 'in use' if top else 'overridden'])
                if top and ext in TEXT:
                    q = Path(out) / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(b)
    with open(Path(out) / '_found.tsv', 'w', encoding='utf-8') as f:
        for r in found + [['ARCHIVE'] + [str(x) for x in a] for a in arch]: f.write('\t'.join(map(str, r)) + '\n'); print(*r, sep=' | ')

def remap(src, merge, out):
    ids, guns, rows = load(merge); any_ = mention(guns)
    link = re.compile(any_.pattern + r'([|:])(0x)?([0-9A-F]{1,8})(?![0-9A-Za-z])', re.I)
    star = re.compile('^' + any_.pattern + r'\|\*\|(.*)$', re.I)
    odd = []; done = {}
    for p in sorted(Path(src).rglob('*')):
        if not p.is_file() or p.name == '_found.tsv': continue
        rel = p.relative_to(src).as_posix(); b = p.read_bytes(); enc = 'utf-8' if b.decode('utf-8', 'ignore').encode() == b else 'cp1252'
        t = b.decode(enc); nl = '\r\n' if '\r\n' in t else '\n'; res = []; c = collections.Counter()
        for n, line in enumerate(t.split(nl), 1):
            m = star.match(line)
            if m:
                new = [f'{NAME}|{int(r["new"], 16):X}|{m[2]}' for r in rows if r['plugin'].lower() == m[1].lower() and r['type'] in ('WEAP', 'OMOD', 'MISC')]
                res += new; c['lines per record'] += len(new); continue
            lost = []
            def sub(m):
                r = ids.get((m[1].lower(), int(m[4], 16) & 0xffffff))
                if not r: lost.append(m[0]); return m[0]
                c['remapped'] += 1; return NAME + m[2] + (m[3] or '') + r['new'].rjust(len(m[4]), '0')
            new = link.sub(sub, line)
            if lost and p.suffix.lower() == '.txt' and len(link.findall(line)) == 1 and not line.lstrip().startswith('#'):
                c['left behind, line dropped'] += 1; odd.append((rel, n, 'dropped', line[:160])); continue
            if lost or any_.search(new): odd.append((rel, n, 'NOT HANDLED' if not line.lstrip().startswith(('#', ';')) else 'comment', line[:160]))
            res.append(new)
        q = Path(out) / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(nl.join(res).encode(enc)); done[rel] = dict(c)
    for k, v in done.items(): print(k, v)
    for o in odd: print(*o, sep=' | ')

if __name__ == '__main__': {'gather': gather, 'remap': remap}[sys.argv[1]](*sys.argv[2:])
