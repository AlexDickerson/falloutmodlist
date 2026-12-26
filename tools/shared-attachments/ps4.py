from ps1 import *
import sys
def bx(m): 
    y=mo(m)
    if not y: return None
    a=[s[1] for s in y[0] if len(s[2]) and not s[3]]
    return np.concatenate(a) if a else None
for w in PG:
    L=[k for k in sorted(FIT[w]) if k in C and O[k]['model'] and re.search('Scope|Sight|Muzzle|LowerRail|Laser|Under|Acc',O[k]['apn'])]
    ps=[x for x in default(w) if O[x]['model']]; print('==',W[w]['full'],w)
    for k in L:
        b=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps if O[x]['ap']!=O[k]['ap']]+[('X',mp(O[k]['model']))])
        a=[s.points for s in b[0] if s.part=='X' and not s.effect]
        if not a: print('   ',O[k]['full'],'none' ); continue
        v=np.concatenate(a); print('   ',O[k]['apn'].replace('ap_','')[:12],O[k]['full'][:46].ljust(46),np.round(v.min(0),2),np.round(v.max(0),2))
