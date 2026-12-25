from hkx import *
def al(o,n): return (o+n-1)//n*n
class Curve: pass
def dq40(b,o):
    v=int.from_bytes(b[o:o+5],'little');k=1/(math.sqrt(2)*2047)
    x=[((v>>(12*i)&0xfff)-2047)*k for i in range(3)];sh=v>>36&3;w=math.sqrt(max(0,1-sum(c*c for c in x)))
    if v>>38&1:w=-w
    x.insert(sh,w);return np.array(x)
def eq40(q):
    q=np.asarray(q,float);q=q/np.linalg.norm(q);sh=int(np.argmax(abs(q)));k=1/(math.sqrt(2)*2047);v=0
    for i,c in enumerate(np.delete(q,sh)): v|=min(4095,max(0,int(round(c/k))+2047))<<(12*i)
    v|=sh<<36|(1<<38 if q[sh]<0 else 0);return v.to_bytes(5,'little')
def basis(kn,p,n,t):
    """B-spline basis values of all n control points at t"""
    kn=list(map(float,kn));B=np.zeros(n)
    s=max(i for i in range(p,n) if kn[i]<=t and (kn[i]<kn[i+1] or i==p)) if t<kn[n] else max(i for i in range(p,n) if kn[i]<kn[i+1])
    N=[1.0]
    for d in range(1,p+1):
        M=[0.0]*(d+1)
        for r in range(d):
            l,h=kn[s-d+1+r],kn[s+1+r];c=N[r]/(h-l) if h>l else 0
            M[r]+=(h-t)*c;M[r+1]+=(t-l)*c
        N=M
    for r in range(p+1):B[s-p+r]=N[r]
    return B
def decode(A):
    b=A.b;st=A.d+A.lf[A.a+0x98];o=st+A.mq;out=[]
    for t in range(A.nt):
        q,pt,rt,sc=b[st+4*t:st+4*t+4];T=[]
        for kind,fl,qt in(('pos',pt,q&3),('rot',rt,q>>2&15),('scl',sc,q>>6&3)):
            c=Curve();c.kind=kind;c.track=t;c.q=qt;c.spl=bool(fl>>4)
            if kind=='rot':
                sz={0:4,1:5,2:6,3:3,4:2,5:16}[qt];c.sz=sz;c.n=0
                if c.spl:
                    c.n=U('<H',b,o)[0]+1;c.p=b[o+2];c.kn=list(b[o+3:o+3+c.n+c.p+1]);o+=3+c.n+c.p+1
                    o=st+al(o-st,{0:4,1:1,2:2,3:1,4:2,5:4}[qt]);c.o=o;o+=sz*c.n
                elif fl&15: o=st+al(o-st,{0:4,1:1,2:2,3:1,4:2,5:4}[qt]);c.o=o;o+=sz;c.n=1
                if c.n: c.cp=np.array([[1,0,0,0]]*c.n,float) if qt!=1 else np.array([dq40(b,c.o+5*i) for i in range(c.n)])
                o=st+al(o-st,4)
            else:
                c.n=0
                if c.spl:
                    c.n=U('<H',b,o)[0]+1;c.p=b[o+2];c.kn=list(b[o+3:o+3+c.n+c.p+1]);o+=3+c.n+c.p+1;o=st+al(o-st,4)
                c.comp=[]
                for i in range(3):
                    if fl>>(4+i)&1: c.comp.append((i,U('<ff',b,o),None));o+=8
                    elif fl>>i&1: c.comp.append((i,None,U('<f',b,o)[0]));o+=4
                sp=[x for x in c.comp if x[1]];w=[1,2][qt];c.w=w
                if c.spl:
                    o=st+al(o-st,w);c.o=o;c.sp=sp;c.cp=np.zeros((c.n,len(sp)))
                    for i in range(c.n):
                        for j,(ax,(lo,hi),_) in enumerate(sp):
                            c.cp[i,j]=lo+(hi-lo)*int.from_bytes(b[o:o+w],'little')/(255 if w==1 else 65535);o+=w
                    o=st+al(o-st,4)
            if c.n: T.append(c)
        out+=T
    A.end=o-st;return out
def sample(c,ts):
    v=np.array([basis(c.kn,c.p,c.n,t)@c.cp for t in ts])
    return v/np.linalg.norm(v,axis=1)[:,None] if c.kind=='rot' else v
if __name__=='__main__':
    for p in sys.argv[1:]:
        A=Anim(p);C=decode(A);print(p.split('animations/')[1],'used',A.end,'of',A.i(A.a+0xa0))
        for c in C:
            if c.spl: 
                v=sample(c,range(A.frames))
                r=v.max(0)-v.min(0)
                if r.max()>(.02 if c.kind=='rot' else .15): j=int(np.argmax(r));print('  ',c.kind,c.track,'n',c.n,'p',c.p,'kn',c.kn[:12],'|',np.round(v[:,j],3).tolist())
