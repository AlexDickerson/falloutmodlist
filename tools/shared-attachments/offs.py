"""Zoom and aim offsets of each shared sight on each gun: the same picture as on the gun it comes from."""
from meshes import *
import draw
nm=None
def models_():
    global nm
    if nm is None:
        if not os.path.exists('/tmp/newmodels.zip'): write()
        nm=newmodels()
    return nm
def hostbuild(w,slot):
    """default parts, with a receiver that offers the slot, without the sight"""
    d=default(w)
    if W[w]['full'] and w[0] in('wzxm4.esp','mwiistango25.esp'):
        if not any(O[p]['ap']!=0 and slot in [apname.get(s) for s in O[p]['slots']] for p in d):
            r=[k for k in FIT[w] if k in C and slot in [apname.get(s) for s in O[k]['slots']] and O[k]['model']]
            if not r: return None
            d=[p for p in d if O[p]['ap']!=O[r[0]]['ap']]+[r[0]]
    return [p for p in d if cat(O[p]['apn'])!='sight']
def put_(w,parts,path):
    """the gun with a shared part (label 'X') in place"""
    l=[(p,mp(O[p]['model'])) for p in parts if O[p]['model']]+[('X',p) for p in ([path] if isinstance(path,str) else path)]
    return aim.assemble.build(models_(),base(w),l)
def center(shapes,part):
    a=[q for q in shapes if q.part==part and q.effect and reticle.MARK.search(q.name+' '+q.path) and not reticle.SKIP.search(q.name+' '+q.path) and np.ptp(q.points,axis=0)[1]<.2]
    a=[q for q in a if re.search(r'^Reticle|^:70|ScopeAiming|reticle|HoloTherm.*031',q.name)] or a
    if not a: a=[q for q in shapes if q.part==part and re.search('GlassRear|_LOD0_',q.name) and np.ptp(q.points,axis=0)[1]<.6]
    q=a[-1] if len(a)>1 and 'HoloTherm' in a[0].name else a[0]
    return (q.points.min(0)+q.points.max(0))/2,q.name
def native(w,slot):
    """zoom of the gun's own small optics"""
    f=[zoom(w,hostbuild(w,slot)+[k])[0] for k in FIT[w] if k in C and O[k]['apn']==slot and O[k]['model'] and not re.search('Iron|Standard',O[k]['full'])]
    f=[max(x,1) for x in f if x<2.2]; return float(np.median(f)) if f else 1.
HOME={}
for k,m,rx in S:
    w=owner[k]; s=asm(w,bld(w,k))[0]; c,n=center(s,k); f=zoom(w,bld(w,k))[0]
    v=view(w,k,c); v=v*np.array([1,SPACE[k[0]][1],1]) # scaled-up sights stay as far from the eye in proportion
    HOME[k]=(c,v,max(f,1.),n)
OV={k for k,_,_ in S if any(x[2]==67 for x in O[k]['pr'])}
def solve(w,slot,k,m):
    parts=hostbuild(w,slot)
    if parts is None: return None
    b=put_(w,parts,NEW[m,'C-IM_Rail_'+SPACE[k[0]][0]])
    if 'X' in b[3] : return 'unplaced'
    c,_=center(b[0],'X'); s=stand(w,parts,'sighted')
    if not s: return 'no pose'
    keep=[(4,0,67,x[3],0,0,0,None) for x in O[k]['pr'] if x[2]==67]
    fov,off,at,nmz=zoom(w,parts)
    if keep: off=np.array(Zb[key(k[0],keep[0][3])][1][3:],float)
    p=s[0]@c+s[1]-off; v=HOME[k][1]; tgt=np.array([0,v[1],.03 if abs(v[2])<.1 else 0]); return p-tgt,s,b,parts,off,c
if __name__=='__main__':
    for k in HOME: print(O[k]['full'][:30].ljust(30),HOME[k][3][:20],np.round(HOME[k][0],2),np.round(HOME[k][1],2),HOME[k][2])
    for (g,a),r in RAIL.items():
        for w in reps(g):
            z=[solve(w,a,k,m) for k,m,_ in S[8:12]]
            print(W[w]['full'],g,a,'fov',native(w,a) if z[0] is not None else '',[np.round(x[0],2).tolist() if isinstance(x,tuple) else x for x in z])
