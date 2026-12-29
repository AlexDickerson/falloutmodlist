from plan_ import *
import aim, reticle
from aim import stand,seen
Zb=aim.Z
def bld(w,part=None):
    d=[p for p in default(w)]
    if part: d=[p for p in d if O[p]['ap']!=O[part]['ap']]+[part]
    return d
def zoom(w,parts,skip67=False):
    at=aim.OWN.get(w); pr=[]
    for p in parts:
        for x in O[p]['pr']:
            if x[2]==67 and x[1]==0: at=key(O[p]['p'],x[3])
            pr.append(x)
    r=Zb.get(at); v=list(r[1]) if r else [1.,0,0,0.,0.,0.]; fov,off=v[0],v[3:]
    for vt,fn,pid,i1,i2,f1,f2,st in pr:
        if pid in(70,71,72): off[pid-70]=f1 if fn==0 else off[pid-70]+f1
        elif pid==49: fov=f1 if fn==0 else fov+fov*f1 if fn==1 else fov+f1
    return fov,np.array(off),at,(r[0] if r else '')
def marks(w,part):
    """reticle/glass centres of the sight in gun space, own zoom"""
    s=asm(w,bld(w,part))[0]; out={'mark':[],'glass':[]}
    for q in s:
        if q.part!=part or not q.effect: continue
        text=q.name+' '+q.path; size=np.ptp(q.points,axis=0)
        if reticle.SKIP.search(text) or size[0]<.1 or size[1]>1.5 or size[0]>12: continue
        out['mark' if reticle.MARK.search(text) else 'glass'].append((q.name,(q.points.min(0)+q.points.max(0))/2,size))
    return out
def view(w,part,p):
    parts=bld(w,part); s=stand(w,parts,'sighted'); fov,off,at,nm=zoom(w,parts)
    return s[0]@p+s[1]-off if s else None
if __name__=='__main__':
    owner={}
    for (t,m),v in P.items():
        for w,k in v: owner.setdefault(k,w)
    for k,m in SD:
        w=owner[k]; mk=marks(w,k); parts=bld(w,k); f,off,at,nm=zoom(w,parts); s=stand(w,parts,'sighted')
        print(k[0][:10],O[k]['full'][:30].ljust(30),'fov %.2f'%f,nm[:20],s and s[2][-30:],np.round(off,2).tolist())
        for t in mk: 
            for n,c,z in mk[t]: print('      ',t,n[:24].ljust(24),np.round(c,2).tolist(),'size',np.round(z,2).tolist(),'view',np.round(view(w,k,c),2).tolist())
