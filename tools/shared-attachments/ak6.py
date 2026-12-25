from ak4 import *
from geo2 import line,U,R_,L_,D
F_=np.array([0,1.,0])
def rec(w,rx='Stock|_Grip$|PistolGrip|gun_Grip|Mag$|Scope|Muzzle'):
    ps=[x for x in default(w) if O[x]['model']]; return aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps if not re.search(rx,O[x]['apn'])])
if __name__=='__main__':
    for w in G:
        b=rec(w); hit=lambda o,d:(line(b,np.array(o,float),d) or [None])[0]
        # sides of the receiver at the trigger
        xs=[]
        for y in(-3.,-2,-1.): 
            for z in(2.6,3.4):
                r,l=hit([30,y,z],L_),hit([-30,y,z],R_)
                if r and l: xs.append(((30-r)+(-30+l))/2)
        xm=float(np.median(xs))
        cov=[]
        for y in(-1.,1,3,5,7):
            r,l=hit([30,y,5.4],L_),hit([-30,y,5.4],R_)
            if r and l: cov.append(((30-r)-30+l)/2)
        rear=[round(-30+t,2) if (t:=hit([xm+dx,-30,z],F_)) else None for z in(1.4,2,2.8,3.4,4,4.4) for dx in(.35,)]
        bot=[round(-30+t,2) if (t:=hit([xm+.5,y,-30],U)) else None for y in(-4.5,-4,-3.5,-3,-2,-1)]
        top=[round(30-t,2) if (t:=hit([xm,y,30],D)) else None for y in(-3,-2,-1,0,1,2,3,4,5,6,7)]
        print(W[w]['full'],w[0][:8],'x mid',round(xm,2),'cover',np.round(cov,2),'rear',rear,'bottom',bot,'top',top)
