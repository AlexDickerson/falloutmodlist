"""Compares our changed records of other plugins with the winning ones, field by field."""
import ap,struct
from omod import subs
from offs import *
from recs import rawtext
fl,ms,rs=ap.rd('/tmp/mod/IronManSharedParts.esp')
def props_(res_,D):
    f=lambda x: x if x==b'\0\0\0\0' else res_(struct.unpack('<I',x)[0]); ns,=struct.unpack_from('<I',D,20); o=24+4*ns; nk,=struct.unpack_from('<I',D,o); o+=4+8*nk; m,=struct.unpack_from('<I',D,4)
    q=[D[o+24*j:o+24*j+24] for j in range(m)]; return (D[8:16],f(D[16:20]),D[20:o]),[(x[:12],f(x[12:16]) if x[0] in(4,6) else x[12:16],f(x[16:20]) if x[0]==9 else x[16:20],x[20:]) for x in q]
mine=lambda v: ((ms+['me'])[v>>24],v&0xffffff)
for t,f,fg,raw_,dd in rs:
    if f>>24>=len(ms): continue
    k=mine(f); p,raw0,d0,f0=db['OMOD'][k][-1]; a=[x for x in subs(d0) if x[0]!=b'MODT']; b=list(subs(dd)); th=lambda v: key(p,v)
    assert [x[0] for x in a]==[x[0] for x in b],k; oth=[]
    for (n,x),(_,y) in zip(a,b):
        if n in(b'MNAM',b'FNAM',b'LNAM'): same=[th(v) for v in struct.unpack('<%dI'%(len(x)//4),x)]==[mine(v) for v in struct.unpack('<%dI'%(len(y)//4),y)]
        elif n in(b'DATA',b'MODL'): continue
        elif n in(b'FULL',b'DESC'): same=rawtext(p,x)==y.rstrip(b'\0') or rawtext(p,x)==y
        else: same=x==y
        if not same: oth.append((n,x[:30],y[:30]))
    h0,p0=props_(th,dict(a)[b'DATA']); h1,p1=props_(mine,dict(b)[b'DATA']); fl2=lambda x: round(struct.unpack('<f',x)[0],3) if isinstance(x,bytes) else x
    print(k[1],p,dict(b)[b'FULL'].decode(),'| head same',h0==h1,'| other fields',oth,'| props',len(p0),len(p1),[(struct.unpack_from('<H',y[0],8)[0],fl2(p0[i][1]) if i<len(p0) else None,fl2(y[1])) for i,y in enumerate(p1) if i>=len(p0) or y!=p0[i]])
