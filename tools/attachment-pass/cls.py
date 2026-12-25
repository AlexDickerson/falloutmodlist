from fit import *
import re
def rx(s): return re.compile(s,re.I)
COL=r'(?<![a-z])(?:FDE|black|RAL ?\d*|foliage green|olive(?: drab)?|OD|ODG|coyote|(?:stealth |dark |wolf |tungsten )?gr[ae]y|bronze|tan|red|blue|green|sand|white|flat dark earth|plum|desert tan|khaki|purple|pink|yellow|orange|gold|silver|brown|ranger green|bk|burnt bronze)(?![a-z])'
SLOT=[ # category, slot regex
('Charms and stickers',rx(r'sticker|charm|velcro|keychain|decal|trinket|talisman|patch(?!work)|doll|plush|emblem|engrav')),
('Reticle shapes and colors',rx(r'reticle|retic|circlecolor|dotcolor|scopeoverlay|InternalMod[BC]_OBS|sightcolor|dot_?colou?r|overlay')),
('Camos and paint',rx(r'paint|camo|skin|material|texture|matswap|colou?r|finish|weaponmat|blueprint|_wrap|_mat$|pattern|variant_?mat')),
('Damage dials',rx(r'damage|modificator|proficien|_dmg|difficulty|power_?lev')),
('Perks and kits',rx(r'perk|legendary|_kit$|wildcard|\btalent')),
('Ammo types as parts',rx(r'ammo|shelltype|ammunition|round_?type|bullet')),
('Scope mode switches',rx(r'scopemode|scope_?mode|zoommode|magnif')),
]
s=defaultdict(list)
for k in FW: s[O[k]['ap']].append(k)
def scls(a):
    for n,r in SLOT:
        if r.search(kw(a)): return n
    return None
if __name__=='__main__':
    T=Counter();P=Counter()
    for a,ks in s.items(): T[scls(a)]+=1;P[scls(a)]+=len(ks)
    print(T,P)
    NORM=rx(r'scope|sight|optic|barrel|muzzle|mag(?![a-z])|magazine|stock|grip|rail|laser|handguard|suppress|receiver|bipod|slide|foregrip|underbarrel|light|bolt|trigger|frame|silencer|cover|_mag')
    for a,ks in sorted(s.items(),key=lambda z:-len(z[1])):
        c=scls(a);n=kw(a)
        if c is None and NORM.search(n):continue
        ex=list(dict.fromkeys(O[k]['full'] for k in sorted(ks,key=lambda k:O[k]['full'])))
        print(c and c[:7],len(ks),sum(bool(C[k]) for k in ks),n,'|',' ; '.join(ex[::max(1,len(ex)//4)][:4])[:110])
