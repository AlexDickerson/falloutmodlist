from recs import *
from shared import *
from bore import pts
import sys
def anims(k): return [n for n in (kw(key(p,struct.unpack_from('<I',x,12)[0])) for p,x in props(k) if pid(x)==31) if n and n.lower().startswith('anims')]
if __name__=='__main__':
    for w in HOSTS:
        if w[0]=='wzxm4.esp' and w[1]!=1: continue
        c=defaultdict(list)
        for k in FIT[w]:
            if k in C and O[k]['model']: c[O[k]['apn']].append(k)
        print('==',W[w]['full'],w[0],{a:len(v) for a,v in c.items() if not re.search('Scope|Muzzle|_Mag$|Sight|Mag|Ammu|eceiver|Material',a)})
