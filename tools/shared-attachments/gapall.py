"""For every barrel of the guns with shared parts: how far the back of a shared muzzle device is from the front of the barrel."""
import sys
from furnbuild import *
from magswap import join
D,kind,z=[('/tmp/mod/','Thread','/tmp/newmodels.zip'),('/tmp/moda/','Muzzle','/tmp/newa.zip'),('/tmp/modp/','Muzzle','/tmp/newp.zip')][int(sys.argv[1])]
nm=aim.assemble.Models(*mo.paths,z); files=[os.path.relpath(os.path.join(a,f),D) for a,_,c in os.walk(D) for f in c if f.endswith('.nif')]; EYE=np.eye(3); hosts=[]; dev=[]
for f in files:
    y=nm(f); P=[q for q in y[1] if q[1]=='P-IM_'+kind]
    if P: hosts.append((f,y,P[0]))
    if any(str(c).startswith('C-IM_'+kind) for c in y[2]) or str(y[2]).find('C-IM_'+kind)>=0: dev.append((f,y))
full=defaultdict(set)
for k,v in O.items():
    if v['model']: full[mp(v['model'])].add(v['full'])
def solid(y): return [(s[0],s[1][np.unique(s[2])]) for s in y[0] if not s[3] and len(s[2])]
print(len(hosts),'barrels',len(dev),'devices')
back={}
for f,y in dev:
    q=np.concatenate([v for _,v in solid(y)]); r=np.hypot(q[:,0],q[:,2]); back[f]=(float(q[:,1].min()),float(q[r<2][:,1].max()))
print('devices back from %.2f to %.2f'%(min(b for b,_ in back.values()),max(b for b,_ in back.values()))); print(sorted((round(b,2),f.split('/')[-1]) for f,(b,_) in back.items())[-6:])
for f,y,p in sorted(hosts,key=lambda x:x[0]):
    bo=y[3].get(p[0],(EYE,np.zeros(3),1.)); at=join(bo,p[2])[1]; best=None
    for n,q in solid(y):
        r=np.hypot(q[:,0]-at[0],q[:,2]-at[2]); v=q[(r<.9)&(r>.2)&(q[:,1]>at[1]-12)]
        if len(v) and (best is None or v[:,1].max()>best[0]): best=(float(v[:,1].max()),n)
    if best is None: print('NONE',f,np.round(at,2),list(full[f])[:2]); continue
    g=at[1]-best[0]; print('%s gap %.2f %-60s %s %s'%('!!' if g>.05 else '  ',g,f[-60:],best[1][:24],list(full[f])[:2]))
