"""AR guns: on every barrel, the worst space between the front of the barrel and the back of each shared or own muzzle device."""
import sys
from furnbuild import *
from magswap import join
D=sys.argv[2] if len(sys.argv)>2 else '/tmp/mod/'; nm=meshes.newmodels(); EYE=np.eye(3); full=defaultdict(set)
for k,v in O.items():
    if v['model']: full[mp(v['model'])].add(v['full'])
def solid(y): return [(s[0],s[1][np.unique(s[2])]) for s in y[0] if not s[3] and len(s[2])]
files=sorted(os.path.relpath(os.path.join(a,f),D) for a,_,c in os.walk(D) for f in c if f.endswith('.nif')); dev=[]; hosts=[]
for f in files:
    y=nm(f)
    for t in 'AKBS':
        if 'C-IM_Thread_'+t in str(y[2]):
            q=np.concatenate([v for _,v in solid(y)]); j=q[:,1].argmin(); e=q[q[:,1]<q[j,1]+.3]; dev.append((t,f.split('/')[-1],e))
    P={p[1][-1]:p for p in y[1] if p[1].startswith('P-IM_Thread_')}
    if P: hosts.append((f,y,P))
if __name__=='__main__':
    n=int(sys.argv[1])
    for f,y,P in hosts[n::4]:
        S=solid(y); g=[]
        for t,name,e in dev:
            p=P[t]; A=join(y[3].get(p[0],(EYE,np.zeros(3),1.)),p[2]); e=e@A[0].T+A[1]; c=(e.min(0)+e.max(0))/2; b=e[:,1].min(); tip=-99
            for _,q in S:
                r=np.hypot(q[:,0]-c[0],q[:,2]-c[2]); v=q[(r<.85)&(r>.15)&(q[:,1]>b-9)]
                if len(v): tip=max(tip,v[:,1].max())
            g.append((b-tip,name))
        g.sort(); print('%s worst %.2f (%s) best %.2f | %s %s'%('!!' if g[-1][0]>.05 else '  ',g[-1][0],g[-1][1][:22],g[0][0],f[7:][-58:],list(full[f])[:2]))
