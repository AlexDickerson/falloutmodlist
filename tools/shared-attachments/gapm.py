import sys
"""How far the back of each muzzle device is from the front of the barrel, on every barrel of the four guns that take shared handguards."""
from furnbuild import *
import furnplug as fp
nm=meshes.newmodels(); GUARD=pickle.load(open('/tmp/guards.pkl','rb'))
def pts(x,m):
    y=x(m); return [(s[0],s[1][np.unique(s[2])]) for s in y[0] if not s[3] and len(s[2])],y
def ring(P,bx,bz,r=.75):
    v=[q[(np.hypot(q[:,0]-bx,q[:,2]-bz)<r)] for _,q in P]; v=[q for q in v if len(q)]; return np.concatenate(v) if v else None
if __name__=='__main__':
    for h in [(MK,RU,M1,M2)[int(sys.argv[1])]]:
        th=np.array(THREAD[h]); print('==',h,'thread',np.round(th,2)); rows=[]
        for w in reps(h)[:1]:
            for k in sorted(FIT[w]):
                if k in C and O[k]['apn']==O[part(h,{MK:"DDM4 9.5 RIS\"$",RU:r"\] Standard",M1:r"\] Standard",M2:r"\] Standard"}[h],'barrel')[0]]['apn'] and O[k]['model']: rows.append(('own',O[k]['full'],mp(O[k]['model'])))
        rows+=[('shared',O[k]['full'],f) for (hh,k),(f,t) in GUARD.items() if hh==h]
        for a,full,m in rows:
            P,y=pts(nm,m); mz=next((p for p in y[1] if p[1].lower()=='p-muzzle'),None)
            if mz is None: print(a,full,'no muzzle point'); continue
            at=np.array(mz[2][1]); bx,bz=(at+th)[0],(at+th)[2]; v=ring(P,bx,bz,.45); tip=v[:,1].max() if v is not None else -99
            print('%-6s %-34s muzzle y %.2f barrel tip %.2f diff %.2f'%(a,full[:34],(at+th)[1],tip,(at+th)[1]-tip))
        # muzzle devices: the back end, measured from the point they hang on
        seen=set()
        for w in reps(h)[:1]:
            for k in sorted(FIT[w]):
                if O[k]['model'] and 'uzzle' in str(O[k]['ap'])+str(kw(O[k]['ap'])) and k in C:
                    f=mp(O[k]['model'])
                    if f in seen: continue
                    seen.add(f); P,y=pts(nm,f); q=np.concatenate([v for _,v in P]); print('   device %-30s back %.2f front %.2f x %.2f z %.2f'%(O[k]['full'][:30],q[:,1].min()-th[1],q[:,1].max()-th[1],np.median(q[:,0]),np.median(q[:,2])))
