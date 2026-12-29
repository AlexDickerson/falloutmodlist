"""Mount geometry on each gun: lower rail surface, top rail, tube, by slices of the built gun."""
from furn2 import *
def built(w,skip=()):
    parts=[p for p in default(w) if O[p]['model'] and kind(O[p]['apn']) not in skip and cat(O[p]['apn'])!='sight']
    return aim.assemble.build(mo,base(w),[(p,mp(O[p]['model'])) for p in parts])
def line(b,o,d,parts=None):
    """distances along d where the line from o crosses a face"""
    out=[]
    for s in b[0]:
        if s.effect or (parts and s.part not in parts): continue
        t=s.points[np.asarray(s.faces)] if hasattr(s,'faces') else s.points[np.asarray(s.triangles)]
        a,e1,e2=t[:,0],t[:,1]-t[:,0],t[:,2]-t[:,0]; h=np.cross(np.broadcast_to(d,e2.shape),e2); q=(e1*h).sum(1); ok=abs(q)>1e-9; q=np.where(ok,q,1)
        f=1/q; r=o-a; u=f*(r*h).sum(1); c=np.cross(r,e1); v=f*(c*d).sum(1); z=f*(e2*c).sum(1)
        out+=list(z[ok&(u>=0)&(v>=0)&(u+v<=1)])
    return sorted(out)
if __name__=='__main__':
    b=built(HOSTS[0]); print([a for a in dir(b[0][0]) if a[0]!='_'])
