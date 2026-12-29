"""Shared pistol parts: how often does one gun's workbench list the same name at the same attach point?"""
from pistsheet import *
import ap,sys
fl,ms,rs=ap.rd(sys.argv[1]); K=lambda x:(ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff); g=defaultdict(list)
for t,f,_,_,dd in rs:
    if t=='OMOD': s=first(dd); g[frozenset(K(x) for x in struct.unpack('<%dI'%(len(s['MNAM'])//4),s['MNAM'])),K(struct.unpack_from('<I',s['DATA'],16)[0]),s['FULL'].rstrip(b'\0').decode()].append(f)
for h,w in WN.items():
    c=Counter()
    for (mk,a,n),l in g.items():
        if mk&set(W[w]['kw']): c[a,n]+=len(l)
    own=Counter((O[k]['ap'],O[k]['full']) for k in FIT[w]) if w in FIT else {}
    d=[x for x in c if c[x]>1]; print(h,W[w]['full'],'shared',sum(c.values()),'listed twice',len(d),'same name as an own part',sum(x in own for x in c))
