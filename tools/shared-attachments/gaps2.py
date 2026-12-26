import sys
from gapm import *
for h in(M2,RU):
  for (hh,k),(f,t) in GUARD.items():
    if hh!=h or (h==RU and k[0]!=MK): continue
    P,y=pts(nm,f); mz=next(p for p in y[1] if p[1].lower()=='p-muzzle'); at=np.array(mz[2][1])+np.array(THREAD[h]); print(h,O[k]['full'],'muzzle',np.round(at,2))
    for n,q in P:
        r=np.hypot(q[:,0]-at[0],q[:,2]-at[2]); v=q[(r<.8)]
        if len(v) and v[:,1].max()>at[1]-9: j=v[:,1].argmax(); e=v[v[:,1]>v[:,1].max()-.6]; er=np.hypot(e[:,0]-at[0],e[:,2]-at[2]); print('    %-40s front %.2f gap %.2f r %.2f-%.2f whole front %.2f cx %.2f cz %.2f'%(n[:40],v[:,1].max(),at[1]-v[:,1].max(),er.min(),er.max(),q[:,1].max(),(e[:,0].min()+e[:,0].max())/2,(e[:,2].min()+e[:,2].max())/2))
