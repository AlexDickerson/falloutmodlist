from ps3 import *
def shapes(w,skip=()):
    ps=[x for x in default(w) if O[x]['model'] and O[x]['apn'] not in skip]; return aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps])[0]
def top(P,F,y,xs=(-.35,-.15,0,.15,.35)):
    """height of the surface at (x,y): highest triangle over each point"""
    out=[]
    a,b,c=P[F[:,0]],P[F[:,1]],P[F[:,2]]
    for x in xs:
        d=(b[:,1]-c[:,1])*(a[:,0]-c[:,0])+(c[:,0]-b[:,0])*(a[:,1]-c[:,1]); ok=abs(d)>1e-9; d=np.where(ok,d,1)
        u=((b[:,1]-c[:,1])*(x-c[:,0])+(c[:,0]-b[:,0])*(y-c[:,1]))/d; v=((c[:,1]-a[:,1])*(x-c[:,0])+(a[:,0]-c[:,0])*(y-c[:,1]))/d
        h=ok&(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6); z=u*a[:,2]+v*b[:,2]+(1-u-v)*c[:,2]
        out.append(z[h].max() if h.any() else np.nan)
    return out
def merged(ss):
    P=[];F=[];n=0
    for s in ss:
        if s.effect or not len(s.faces): continue
        P.append(s.points);F.append(np.asarray(s.faces)+n);n+=len(s.points)
    return np.concatenate(P),np.concatenate(F)
if __name__=='__main__':
    for w in PG:
        try: P,F=merged(shapes(w))
        except ValueError: print('none',w,base(w),[mp(O[x]['model']) for x in default(w) if O[x]['model']]); continue
        print('==',W[w]['full'],w[0])
        print('   ',' '.join('%4.1f'%y for y in np.arange(-2.5,7,.5)))
        for j,x in enumerate((-.35,0,.35)): print('   ',' '.join('%4.2f'%top(P,F,y+.013,(x+.007,))[0] for y in np.arange(-2.5,7,.5)))
