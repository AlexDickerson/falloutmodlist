"""ready\\<home mod>\\... with what goes in, and manifest.tsv: action, mod, file, MD5 now live, MD5 new.

SNAP names the plugin snapshot the build was made from; without it, _live-plugins."""
import csv, hashlib, json, os, shutil, sys
from pathlib import Path
sys.path[:0] = ['tools']
from kind import ARMOR, NAME
md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
B = Path('build'); out = Path('ready'); GUNS = NAME.replace('IronMan', 'Iron Man - ').removesuffix('.esp'); SNAP = Path(os.environ.get('SNAP', '../_live-plugins')); rows = []
man = {r['plugin'].lower(): r for r in csv.DictReader(open(SNAP / 'manifest.tsv', encoding='utf-8'), delimiter='\t')}
rep = json.load(open(B / 'merge/report.json')); live = {f.name.lower(): md5(f) for f in SNAP.glob('*.es[lp]')}; old = {x.lower() for x in rep['guns'] + rep['empty']}
def put(src, mod, rel, action, live='', data=None):
    q = out / mod / rel; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(data if data is not None else Path(src).read_bytes()); rows.append((action, mod, rel, live, md5(q)))
for f in sorted(os.listdir(B / 'pack'), key=str.lower):
    if f.startswith('_'): shutil.copyfile(B / 'pack' / f, out / f'New Features{f}'); continue
    m = man.get(f.lower())
    if f == NAME or f.lower() in old: put(B / 'pack' / f, GUNS, f, 'new' if not m else 'empty loader')
    else: put(B / 'pack' / f, m['mod'], f, 'replace', live[f.lower()])
for n in sorted(old): rows.append(('to the backup', man[n]['mod'], man[n]['plugin'], live[n], ''))
found = [l.rstrip('\n').split('\t') for l in open(B / 'lists-in/_found.tsv', encoding='utf-8')]
for mod, rel, state in (x for x in found if len(x) == 3):
    if state != 'in use' or not (B / 'lists-out' / rel).is_file() or any(s in rel for s in ('GunMover', 'CasingFramework', 'DataFiles', 'MagazineWindows')): continue
    if 'RobCo' in rel: rows.append(('to the backup', mod, rel, md5(B / 'lists-in' / rel), '')); continue
    put(B / 'lists-out' / rel, mod, rel, 'replace', md5(B / 'lists-in' / rel))
if not ARMOR:
    ini = '\r\n'.join((B / 'lists-out/F4SE/Plugins/RobCo_Patcher/weapon' / f).read_text().strip() for f in ('F2000.esp.ini', 'MP443.esp.ini')) + '\r\n'
    put(None, GUNS, 'F4SE/Plugins/RobCo_Patcher/weapon/IronManGuns.esp.ini', 'new', data=ini.encode())
with open(out / 'manifest.tsv', 'w', encoding='utf-8', newline='\n') as f:
    f.write('action\tmod\tfile\tmd5 live\tmd5 new\n'); [f.write('\t'.join(r) + '\n') for r in rows]
import collections; print(collections.Counter(r[0] for r in rows)); [print(*r) for r in rows if not r[2].endswith(('.esp', '.esl'))]
