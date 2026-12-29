from al import *
import re
L=defaultdict(list)
for k,o in O.items():
    if o['lnam']: L[o['lnam']].append(k)

ex=[(k,v) for k,v in L.items() if len(v)>1 and all(x in C for x in v)]

cat=lambda a: 'sight' if re.search('Scope|Sight$',a) and 'Rail' not in a and 'Mount' not in a else 'muzzle' if re.search('Muzzle|Suppressor',a) else 'mag' if a.endswith('Mag') else None
import re
P={}
for w in AG:
    if w[0].startswith('f4nv'): continue
    for k in FIT[w]:
        o=O[k]; t=cat(o['apn'])
        if t and k in C and o['model']: P.setdefault((t,mp(o['model'])),[]).append((w,k))
if __name__=='__main__':
  for t in('sight','muzzle','mag'):
    print('#####',t)
    for (tt,m),v in sorted(P.items(),key=lambda x:(x[1][0][0],x[0])):
        if tt!=t: continue
        x=mo(m); 
        if not x: print('NOMODEL',m); continue
        n=sum(len(s[2]) for s in x[0] ); q=np.concatenate([s[1] for s in x[0]]+[np.zeros((1,3))]) 
        q=q[:-1] if len(q)>1 else q
        o=O[v[0][1]]
        print(v[0][0][0][:14].ljust(14),len(v),o['full'][:44].ljust(44),'tris',n,'lo',np.round(q.min(0),1).tolist(),'hi',np.round(q.max(0),1).tolist(),'slots',len(o['slots']),[p[1] for p in x[1]][:3])
