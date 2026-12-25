from plan_ import *
def pts(m,k=None):
    y=mo(m); return np.concatenate([s[1] for s in y[0] if len(s[2]) and not s[3]] or [np.zeros((0,3))])
def slc(q,a,b):
    v=q[(q[:,1]>=a)&(q[:,1]<=b)]
    if not len(v): return None
    lo,hi=v.min(0),v.max(0); return np.round([(lo[0]+hi[0])/2,(lo[2]+hi[2])/2,(hi[0]-lo[0])/2,(hi[2]-lo[2])/2],2).tolist()
if __name__=='__main__':
    done=set()
    for w in HOSTS:
        if w[0] in done: continue
        done.add(w[0]); print('=====',W[w]['full'],w[0])
        for pt in('p-muzzle','p-brake'):
            for m,k in modelsof(w,pt).items():
                y=mo(m); p=next(p for p in y[1] if p[1].lower()==pt); q=pts(m)
                if not len(q): print('  no geo',m); continue
                c=np.round(p[2][1],2); e=q[:,1].max()
                # thinnest front: tube within .6 of axis
                print('  B',m.split('/')[-1][:26].ljust(26),'P',c.tolist(),'front y %.2f -P %.2f'%(e,e-c[1]),'end[x z rx rz]',slc(q,e-.3,e),slc(q,e-1.5,e-1))
        for (t,m),v in P.items():
            if t=='muzzle' and any(x[0]==w for x in v):
                q=pts(m)
                if len(q): print('  M',O[v[0][1]]['full'][:34].ljust(34),'y %.2f..%.2f'%(q[:,1].min(),q[:,1].max()),'rear',slc(q,q[:,1].min(),q[:,1].min()+.4),'mid',slc(q,q[:,1].mean()-.5,q[:,1].mean()+.5))
