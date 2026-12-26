"""Armor attachments: which armor each fits, what it changes, how it is obtained."""
# reads the installed tiers too
import os; os.environ.setdefault('SKIP', 'ironmanarmormods.esp')
import os, sys, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'armor-tiers'))
from data import *

def fid(k): return '%s:%06X' % k if isinstance(k, tuple) else ''
ARMOR_OMODS = [k for k in by['OMOD'] if G(k, 'DATA') and G(k, 'DATA')[0][10:14] == b'ARMO']

def targets(k): return keys(k, 'MNAM')
def point(k): return attach(k)[0]
def model(k):
    v = G(k, 'MODL'); return v[0].rstrip(b'\0').decode('cp1252') if v else ''

# recipes and loose items
recipe = collections.defaultdict(list)
for k in by['COBJ']:
    for c in keys(k, 'CNAM'):
        if c: recipe[c].append(k)
def loose(k):
    return [x for x in keys(k, 'LNAM') if x]

# armor -> its own keywords (instantiation filter) and attach points
APPR = {k: set(keys(k, 'APPR')) for k in by['ARMO']}
KW = {k: set(keys(k, 'KWDA')) for k in by['ARMO']}
default_of = collections.defaultdict(set)
def spread(k, m, seen):
    if m in seen: return
    seen.add(m); default_of[m].add(k)
    if m in rec and rec[m][0] == 'OMOD':
        for i in attach(m)[1]: spread(k, i, seen)
for k in by['ARMO']:
    seen = set()
    for c in combos(k):
        for m in c[1]: spread(k, m, seen)

def slots_of(k):
    """attach points an armor offers, its own plus those its fitting mods add"""
    return APPR[k]
def adds(m):
    p, raw = pl(m), G(m, 'DATA')[0]
    return {p.key(u32(raw, 24 + 4 * i)) for i in range(u32(raw, 20))}
fits = collections.defaultdict(set)
for a in by['ARMO']:
    if not APPR[a]: continue
    have = set(APPR[a]); cand = [m for m in ARMOR_OMODS if (set(targets(m)) & KW[a]) or not targets(m)]
    while True:
        new = {x for m in cand if point(m) in have for x in adds(m)} - have
        if not new: break
        have |= new
    for m in cand:
        if point(m) in have: fits[m].add(a)

# ---- what a part does
GUNPT = re.compile(r'^ap_gun|^ap_melee|_ap_gun|WestTek', re.I)
PARTS = [m for m in ARMOR_OMODS if not re.match(r'ap_gun|ap_melee|_mgp_ap_gun', edid(point(m)))]
def effects(m):
    """-> dict: prot (rating/damage type numbers), rad, util (stat or enchantment), look"""
    e = dict(rating=0, energy=0, rad=0, other=[], util=[], look=[])
    for prop, how, a, b, _ in allprops(m):
        if prop == 6: e['rating'] += a
        elif prop == 9:
            n = edid(a)
            if n == 'dtEnergy': e['energy'] += b
            elif 'Radiation' in n: e['rad'] += b
            elif b: e['other'].append('%s %g' % (n, b))
        elif prop == 10 and b: e['util'].append('%s %+g' % (edid(a), b))
        elif prop == 0: e['util'].append(edid(a))
        elif prop in (7, 12, 13): e['look'].append((PN[prop], a))
    if model(m) and not re.search(r'gmo|dummy|WorkshopArmor', model(m), re.I): e['look'].append(('Model', model(m)))
    return e
