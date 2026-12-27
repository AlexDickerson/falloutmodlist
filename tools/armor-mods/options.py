"""options.tsv: what a suit editor may offer. One row per suit family, body part, kind and choice; left and right share a row.
usage: PLUGINS=<folder> python3 options.py <out>"""
from plan import *
SIDE = [(r'belt|radio|armband|canister|cannister|patch|pouch|backpack|bandolier', 'accessories'), (r'torso|chest|vest(?!ig)|shirt|coat', 'torso'), (r'leg(?!end|acy)|pants|boots|knee', 'legs'),
        (r'(?<![a-z])[lr]?_?arm(?!or|y|ed|our)|glove|wrist', 'arms'), (r'helmet|head|mask|visor|goggle|hat(?![a-z])|glass|lens', 'head')]
CLS = [(r'size_?(c|3)|heavy', 'heavy'), (r'size_?(b|2)|medium', 'medium'), (r'size_?(a|1)|light', 'light')]
rows = {}
for m in PARTS:
    v, why, _ = V = judge(m)
    if v != 'keep' or not full(m).strip() or re.match(r'mod_|synth_', full(m)): continue
    s = edid(m).lower(); t = edid(point(m)).lower() + ' ' + full(m).lower(); part = next((w for p, w in SIDE if re.search(p, t)), None) or next((w for p, w in SIDE if re.search(p, s)), 'whole suit'); cls = ''
    look = effects(m)['look']
    if why == 'weight class': kind = 'size'; cls = next((w for p, w in CLS if re.search(p, s)), '')
    elif look and all(a in ('Swap', 'Color') for a, _ in look): kind = 'paint'
    else: kind = 'extra'
    swaps = ', '.join(fid(b) for a, b in look if a == 'Swap')
    key = (family(m), part, kind, LOOKS.get(m) or clean(full(m)), cls, swaps)
    rows.setdefault(key, []).append(m)
with open(os.path.join(sys.argv[1], 'options.tsv'), 'w') as f:
    f.write('suit family\tbody part\tkind\tname\tclass\tmaterial swap\tattachments\teditor ids\tnote\n')
    for k, ms in sorted(rows.items()): f.write('\t'.join(k + (', '.join(map(fid, ms)), ', '.join(map(edid, ms)), judge(ms[0])[1])) + '\n')
print(len(rows), collections.Counter(k[2] for k in rows))
