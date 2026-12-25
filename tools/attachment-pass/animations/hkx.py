"""Reads and edits the timing, fire events and movement of a Havok 2014 spline-compressed animation, in place."""
import struct,sys,math
import numpy as np
U=struct.unpack_from
class Anim:
    def __init__(s,path):
        s.b=bytearray(open(path,'rb').read());b=s.b
        assert b[:8]==bytes.fromhex('57e0e05710c0c010')
        hs=64+(U('<H',b,62)[0] if U('<h',b,62)[0]>0 else 0) if U('<i',b,12)[0]>=11 else 64
        n=U('<i',b,20)[0];s.sec=[]
        for i in range(n):
            o=hs+i*64;s.sec.append((bytes(b[o:o+19]).split(b'\0')[0].decode(),)+U('<7I',b,o+20))
        cn,data=s.sec[0],s.sec[-1];s.d=data[1];s.lf={};s.obj={}
        for o in range(data[2],data[3]-7,8):
            a,t=U('<ii',b,s.d+o)
            if a>=0:s.lf[a]=t
        s.gf={}
        for o in range(data[3],data[4]-11,12):
            a,x,t=U('<iii',b,s.d+o)
            if a>=0:s.gf[a]=t
        for o in range(data[4],data[5]-11,12):
            a,x,t=U('<iii',b,s.d+o)
            if a>=0:
                e=b.index(b'\0',cn[1]+t);s.obj.setdefault(bytes(b[cn[1]+t:e]).decode(),[]).append(a)
        s.a=s.obj['hkaSplineCompressedAnimation'][0]
        a=s.a
        s.duration=s.f(a+0x14);s.nt,s.nf=s.i(a+0x18),s.i(a+0x1c)
        s.frames,s.blocks,s.mfb,s.mq=[s.i(a+x) for x in(0x38,0x3c,0x40,0x44)]
        s.bd,s.bid,s.fd=[s.f(a+x) for x in(0x48,0x4c,0x50)]
    def f(s,o): return U('<f',s.b,s.d+o)[0]
    def i(s,o): return U('<i',s.b,s.d+o)[0]
    def setf(s,o,v): struct.pack_into('<f',s.b,s.d+o,v)
    def notes(s):
        out=[]
        t=s.lf.get(s.a+0x28);n=s.i(s.a+0x30)
        for k in range(n):
            q=t+24*k
            for j in range(s.i(q+16)):
                p=s.lf[q+8]+16*j;t_=s.lf.get(p+8);x=None if t_ is None else s.d+t_;out.append((s.f(p),'' if x is None else bytes(s.b[x:s.b.index(b'\0',x)]).decode(),p,q))
        return out
    def scale(s,k):
        for o in(0x14,0x48,0x50): s.setf(s.a+o,s.f(s.a+o)*k)
        s.setf(s.a+0x4c,s.f(s.a+0x4c)/k)
        for _,_,p,_ in s.notes(): s.setf(p,s.f(p)*k)
        for o in s.obj.get('hkaDefaultAnimatedReferenceFrame',[]): s.setf(o+0x40,s.f(o+0x40)*k)
    def data(s):
        o=s.lf[s.a+0x98] if s.a+0x98 in s.lf else None
        return o
if __name__=='__main__':
    for p in sys.argv[1:]:
        A=Anim(p);print(p.split('animations/',1)[1]);print('  dur %.4f tracks %d floats %d frames %d blocks %d mfb %d mask %d bd %.4f 1/bd %.4f fd %.4f'%(A.duration,A.nt,A.nf,A.frames,A.blocks,A.mfb,A.mq,A.bd,A.bid,A.fd),list(A.obj))
        print('  ',[(round(t,4),n) for t,n,_,_ in A.notes()], {hex(k-A.a):(hex(v),A.i(k+8)) for k,v in A.lf.items() if A.a<=k<A.a+0xb0}, [ (round(A.f(o+0x40),4)) for o in A.obj.get('hkaDefaultAnimatedReferenceFrame',[])])
