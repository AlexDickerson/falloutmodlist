"""Finds the rear lens of scope models: the axis with the most round rings, and the rearmost ring on it.

    python -B lens_place.py names.json out.json <models.zip> [...]

names.json is a list of model paths. Places are in the model's own space, along Y from eye to muzzle.
"behind" is how far other parts reach behind that ring. Check scopes with few rings, a short length or a large "behind".
"""
import json, multiprocessing as mp, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'see-through-scopes'))
import assemble
def rings(V):
    """circles among points that share a Y: (y, cx, cz, r, coverage)"""
    out=[]; rng=np.random.default_rng(0)
    q=np.round(V[:,1]/.04).astype(int)
    for k in np.unique(q):
        P=np.unique(V[abs(V[:,1]-k*.04)<.03][:,[0,2]].round(3),axis=0)
        for _ in range(4):
            if len(P)<8: break
            n=120; idx=rng.integers(0,len(P),(n,3)); a,b,c=P[idx[:,0]],P[idx[:,1]],P[idx[:,2]]
            d=2*(a[:,0]*(b[:,1]-c[:,1])+b[:,0]*(c[:,1]-a[:,1])+c[:,0]*(a[:,1]-b[:,1]))
            ok=abs(d)>1e-3; a,b,c,d=a[ok],b[ok],c[ok],d[ok]
            if not len(d): break
            A,B,C=(a**2).sum(1),(b**2).sum(1),(c**2).sum(1)
            x=(A*(b[:,1]-c[:,1])+B*(c[:,1]-a[:,1])+C*(a[:,1]-b[:,1]))/d; z=(A*(c[:,0]-b[:,0])+B*(a[:,0]-c[:,0])+C*(b[:,0]-a[:,0]))/d
            r=np.hypot(a[:,0]-x,a[:,1]-z); g=(r>.35)&(r<3); x,z,r=x[g],z[g],r[g]
            if not len(r): break
            D=np.hypot(P[:,0]-x[:,None],P[:,1]-z[:,None]); hit=abs(D-r[:,None])<.02
            bins=np.floor((np.arctan2(P[:,1]-z[:,None],P[:,0]-x[:,None])+np.pi)/(2*np.pi)*12).astype(int)%12
            cov=np.array([len(np.unique(bins[i][hit[i]])) for i in range(len(r))]); i=np.lexsort((hit.sum(1),cov))[-1]
            if cov[i]<9 or hit[i].sum()<8: break
            out.append((k*.04,x[i],z[i],r[i],cov[i])); P=P[~hit[i]]
    return np.array(out)
def eye(V):
    R=rings(V)
    if not len(R): return None
    best=max(range(len(R)),key=lambda i:(len(set(R[(np.hypot(R[:,1]-R[i,1],R[:,2]-R[i,2])<.05)][:,0].round(2)))*1.0))
    on=R[np.hypot(R[:,1]-R[best,1],R[:,2]-R[best,2])<.06]
    ys=np.unique(on[:,0].round(2)); y0=on[:,0].min(); rear=on[on[:,0]<y0+.35]
    outer=rear[:,3].max(); inner=rear[rear[:,3]>=.6*outer][:,3].min()
    c=np.median(on[:,1:3],0); front=on[:,0].max()
    return dict(center=[round(float(c[0]),3),round(float(y0),3),round(float(c[1]),3)],inner=round(float(inner),3),outer=round(float(outer),3),rings=len(ys),length=round(float(front-y0),2),behind=round(float(y0-V[:,1].min()),2))
def one(n):
    global ms
    try:
        m=ms(n); 
        if not m: return n,'missing'
        s=[x for x in m[0]]
        if not s: return n,'empty'
        return n,eye(np.vstack([x[1] for x in s]))
    except Exception as e: return n,'error '+repr(e)
def init(*zips):
    global ms; ms=assemble.Models(*zips)
if __name__=='__main__':
    names=json.load(open(sys.argv[1]))
    with mp.Pool(4,init,sys.argv[3:]) as p: out=dict(p.imap_unordered(one,names,2))
    json.dump(out,open(sys.argv[2],'w'),indent=0)
