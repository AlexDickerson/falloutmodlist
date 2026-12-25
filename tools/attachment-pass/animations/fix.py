"""Beretta 93R and Auto-9: one round per single shot, and automatic fire at the speed of the author's burst (0.078 s a round).
python3 fix.py <folder with the original animations> <new folder>. Edits numbers in place; no record in the file moves."""
from spl import *
import os
PERIOD=0.0777
SLIDE={29,30,31}      # bones of the gun that go back and forth with every round
def put(A,c,cp):
    b=A.b
    if c.kind=='rot':
        if c.q!=1: raise Exception('rotation format')
        for i,q in enumerate(cp): b[c.o+5*i:c.o+5*i+5]=eq40(q)
        return
    m=255 if c.w==1 else 65535;o=c.o
    for i in range(c.n):
        for j,(ax,(lo,hi),_) in enumerate(c.sp):
            v=0 if hi==lo else round((cp[i,j]-lo)/(hi-lo)*m);b[o:o+c.w]=min(m,max(0,v)).to_bytes(c.w,'little');o+=c.w
def one_shot(A,keep=1):
    ev=A.notes();assert ev[0][1]=='weaponFire' and {n for _,n,_,_ in ev}<={'weaponFire',''} and len({q for *_,q in ev})==1 and ev[0][0]==0
    struct.pack_into('<i',A.b,A.d+ev[0][3]+16,keep)
def movement(A,sighted):
    n=0;last=A.frames-1
    for c in decode(A):
        if not c.spl: continue
        g=[sum(c.kn[i+1:i+1+c.p])/c.p for i in range(c.n)];cp=c.cp.copy()
        if c.kind=='pos' and c.track in SLIDE:
            rest=sample(c,[last])[0]
            for i,x in enumerate(g):
                if x>1: cp[i]=c.cp[i]+(rest-c.cp[i])*min(1,x-1) if x<2 else rest
        elif sighted:        # aiming, the gun stays back until the third round; let it come forward after the first
            if c.kind=='rot' and c.q!=1: continue
            s=sample(c,[min(x+4,last) for x in g]);cp=np.array([c.cp[i] if x<1 else s[i] for i,x in enumerate(g)])
        else: continue
        put(A,c,cp);n+=1
    return n
def faster(A):
    ev=A.notes();n=len(ev);assert n==4
    for i,(_,_,p,_) in enumerate(ev): A.setf(p,A.duration*i/n)       # even, also over the loop
    A.scale(PERIOD*n/A.duration)
if __name__=='__main__':
    src,dst=sys.argv[1:]
    for r,_,fs in os.walk(src):
        for f in sorted(fs):
            p=os.path.join(r,f);rel=os.path.relpath(p,src)
            if 'jiggle' in f or 'additive' in f or 'idle' in f: continue
            A=Anim(p);first='_1stperson' in rel;what=''
            if 'fireauto' in f and first: faster(A);what='faster'
            elif 'firesingle' in f and len(A.notes())>1:
                # In third person this file only moves the gun; the body's own animation, the game's one for pistols, also fires.
                # On the first pull with the gun lowered the two were 0.1 s apart, so two rounds left. Only the body's stays.
                slave='slave' in f;one_shot(A,0 if slave else 1);what='no shot of its own' if slave else 'one shot'
                if first: what+=', %d curves'%movement(A,'sighted' in f)
            else: print('left alone',rel,[t for t,*_ in A.notes()]);continue
            q=os.path.join(dst,rel);os.makedirs(os.path.dirname(q),exist_ok=True);open(q,'wb').write(A.b)
            B=Anim(q);decode(B);print(rel.split('animations/')[1],what,'| %.4f s'%B.duration,[round(t,4) for t,*_ in B.notes()],'bytes changed',sum(x!=y for x,y in zip(B.b,open(p,'rb').read())),'size same',len(B.b)==os.path.getsize(p))
