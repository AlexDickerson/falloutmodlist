"""Reads the bones of a Fallout 4 animation file (.hkx, Havok 2014, spline compressed)."""
import math
import struct


def pack(b):
    u=lambda f,o:struct.unpack_from('<'+f,b,o)
    pred=u('H',0x3e)[0]; h=64+(pred if pred!=0xffff else 0); ns=u('i',20)[0]; secs=[]
    for i in range(ns):
        o=h+i*64; nm=b[o:o+19].split(b'\0')[0].decode(); secs.append((nm,)+u('7I',o+20))
    D=[s for s in secs if s[0]=='__data__'][0]; C=[s for s in secs if s[0]=='__classnames__'][0]
    base=D[1]; loc={};glo={};vir={}
    for o in range(base+D[2],base+D[3],8):
        a,t=u('iI',o); 
        if a>=0: loc[a]=t
    for o in range(base+D[3],base+D[4]-11,12):
        a,s,t=u('iII',o)
        if a>=0: glo[a]=t
    for o in range(base+D[4],base+D[5]-11,12):
        a,s,t=u('iII',o)
        if a>=0:
            q=C[1]+t; vir[a]=b[q:b.index(b'\0',q)].decode()
    return b[base:base+D[2]],loc,glo,vir
def quat(b,p,q):
    if q==1:
        v=int.from_bytes(b[p:p+5],'little'); c=[((v>>(12*i))&0xfff)-2047 for i in range(3)]; sh=(v>>36)&3; sg=(v>>38)&1; fr=0.000345436
        c=[x*fr for x in c]
    elif q==2:
        x,y,z=struct.unpack_from('<3H',b,p); sh=((y>>14)&2)|((x>>15)&1); sg=z>>15; c=[((k&0x7fff)-0x3fff)*0.000043161 for k in (x,y,z)]
    elif q==5: return struct.unpack_from('<4f',b,p)
    else: raise Exception('q%d'%q)
    w=math.sqrt(max(0,1-sum(k*k for k in c))); w=-w if sg else w
    r=c[:]; r.insert(sh,w); return tuple(r)
QS={0:4,1:5,2:6,3:3,4:2,5:16}; QA={0:4,1:1,2:2,3:1,4:2,5:4}
def deboor(kn,deg,P,t):
    n=len(P)-1; k=deg
    while k<n and t>=kn[k+1]: k+=1
    d=[list(P[j+k-deg]) for j in range(deg+1)]
    for r in range(1,deg+1):
        for j in range(deg,r-1,-1):
            a0=kn[j+k-deg]; a1=kn[j+1+k-r]; a=0 if a1==a0 else (t-a0)/(a1-a0)
            d[j]=[(1-a)*x+a*y for x,y in zip(d[j-1],d[j])]
    return d[deg]
class Anim:
    def __init__(s,path):
        b=open(path,'rb').read(); d,loc,glo,vir=pack(b); s.err=None
        inv={v:k for k,v in vir.items()}
        s.kind=[v for v in vir.values() if v.startswith('hka') and 'Animation' in v and v.endswith('Animation')]
        o=inv['hkaSplineCompressedAnimation']; u=lambda f,p:struct.unpack_from('<'+f,d,p)
        s.dur=u('f',o+20)[0]; s.nt=u('i',o+24)[0]; nf=u('i',o+28)[0]
        s.frames,nb,s.mfb,mq=u('4i',o+56); s.bd,_,s.fd=u('3f',o+72)
        bo=loc[o+88]; s.bo=u('%dI'%nb,bo); s.data=d[loc[o+152]:loc[o+152]+u('i',o+160)[0]]
        s.ann=[]
        if o+40 in loc:
            at=loc[o+40]
            for i in range(u('i',o+48)[0]):
                q=at+24*i
                if q+8 in loc:
                    for j in range(u('i',q+16)[0]):
                        e=loc[q+8]+16*j; tm=u('f',e)[0]
                        if e+8 in loc: p=loc[e+8]; s.ann.append((round(tm,3),d[p:d.index(b'\0',p)].decode('latin1')))
        s.ann.sort()
        bi=inv['hkaAnimationBinding']; s.skel=None
        if bi+16 in loc: p=loc[bi+16]; s.skel=d[p:d.index(b'\0',p)].decode()
        n=u('i',bi+40)[0]; s.bones=list(u('%dh'%n,loc[bi+32])) if n else list(range(s.nt))
        s.blocks=[s.dec(x,mq,nf) for x in s.bo]
    def dec(s,o,mq,nf):
        d=s.data; m=[struct.unpack_from('4B',d,o+4*i) for i in range(s.nt)]; p=o+mq; al=lambda p,a:o+((p-o+a-1)//a)*a; out=[]
        def vec(p,q,fl,df):
            sp=fl>>4&7; st=fl&7
            if sp:
                n,deg=struct.unpack_from('<HB',d,p); p+=3; kn=d[p:p+n+deg+2]; p=al(p+n+deg+2,4); R=[]
                for a in range(3):
                    if sp>>a&1: R.append(struct.unpack_from('<2f',d,p)); p+=8
                    elif st>>a&1: R.append(struct.unpack_from('<f',d,p)[0]); p+=4
                    else: R.append(df)
                P=[]
                if q: p=al(p,2)
                for _ in range(n+1):
                    v=[]
                    for a in range(3):
                        if sp>>a&1:
                            if q: x=struct.unpack_from('<H',d,p)[0]/65535; p+=2
                            else: x=d[p]/255; p+=1
                            v.append(R[a][0]+x*(R[a][1]-R[a][0]))
                        else: v.append(R[a])
                    P.append(v)
                return al(p,4),(kn,deg,P)
            v=[]
            for a in range(3):
                if st>>a&1: v.append(struct.unpack_from('<f',d,p)[0]); p+=4
                else: v.append(df)
            return p,v
        for qz,pf,rf,sf in m:
            p,T=vec(p,qz&3,pf,0.0)
            rq=qz>>2&15
            if rf>>4:
                n,deg=struct.unpack_from('<HB',d,p); p+=3; kn=d[p:p+n+deg+2]; p=al(p+n+deg+2,QA[rq]); P=[]
                for _ in range(n+1): P.append(quat(d,p,rq)); p+=QS[rq]
                Rr=(kn,deg,P); p=al(p,4)
            elif rf&15: p=al(p,QA[rq]); Rr=quat(d,p,rq); p=al(p+QS[rq],4)
            else: Rr=(0,0,0,1)
            p,S=vec(p,qz>>6&3,sf,1.0)
            out.append((T,Rr))
        return out
    def at(s,tr,t):
        f=t/s.fd; b=min(int(f//(s.mfb-1)),len(s.blocks)-1); lf=f-b*(s.mfb-1); T,R=s.blocks[b][tr]
        if isinstance(T,tuple): T=deboor(*T,lf)
        if isinstance(R[2],list): R=deboor(*R,lf)
        n=math.sqrt(sum(x*x for x in R)); return tuple(T),tuple(x/n for x in R)
