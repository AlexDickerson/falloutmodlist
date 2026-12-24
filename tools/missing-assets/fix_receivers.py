"""Give the named guns that lack a receiver (or carry the wrong grip) the missing part, in WeaponBalance.esp."""
import hashlib
import struct
import sys

import esp

SRC, OUT = sys.argv[1:3]
SP='combinedarmsnv.esp'; SG='[cod]sig-family.esp'; WZ='wzxm4.esp'
FIX={(SP,0x1E4B0):0x83523,(SG,0x1F7):0x22A}
FIX.update({(WZ,x):0x19F for x in(0x20C,0x20D,0x20E,0x20F)})
FIX.update({(WZ,x):0x5B for x in(0x213,0x2BE,0x2A5,0x28F,0x291)})
SWAP={('mwmpapa5.esp',0x143):(0x81,0x114)}
raw=open(SRC,'rb').read(); p=esp.Plugin(SRC,'weaponbalance.esp'); done=[]
def rec(off,end):
    out=b''
    while off<end:
        sig=raw[off:off+4]; size,=struct.unpack_from('<I',raw,off+4)
        if sig==b'GRUP':
            body=rec(off+24,off+size); out+=raw[off:off+4]+struct.pack('<I',len(body)+24)+raw[off+8:off+24]+body; off+=size; continue
        fl,form=struct.unpack_from('<II',raw,off+8); body=raw[off+24:off+24+size]
        k=p.key(form) if sig==b'WEAP' else None
        if k in FIX:
            assert not fl&0x40000
            new=b''; n=0; pos=0
            while pos<len(body):
                s=body[pos:pos+4]; z,=struct.unpack_from('<H',body,pos+4); d=body[pos+6:pos+6+z]; assert s!=b'XXXX'
                if s==b'OBTS':
                    n+=1; at=16+4*d[15]+2; inc,=struct.unpack_from('<I',d); part=(form&0xff000000)|FIX[k]
                    assert part not in [struct.unpack_from('<I',d,at+7*i)[0] for i in range(inc)]
                    d=struct.pack('<I',inc+1)+d[4:at]+struct.pack('<IBBB',part,0,0,1)+d[at:]
                new+=s+struct.pack('<H',len(d))+d; pos+=6+z
            assert n==1; done.append(k); body=new
        if k in SWAP:
            old,nw=[struct.pack('<I',(form&0xff000000)|x) for x in SWAP[k]]
            tail=b'\x00\x00\x01'
            assert not fl&0x40000 and body.count(old+tail)==1
            body=body.replace(old+tail,nw+tail); done.append(k)
        out+=sig+struct.pack('<I',len(body))+raw[off+8:off+24]+body; off+=24+size
    return out
new=rec(0,len(raw)); assert sorted(done)==sorted([*FIX,*SWAP])
o=OUT; open(o,'wb').write(new)
print(hashlib.md5(raw).hexdigest(),len(raw),'->',hashlib.md5(new).hexdigest(),len(new))
a={p.key(f):(s,fl,p.data(fl,o_,z)) for s,f,fl,o_,z in p.records({s for s,_,_ in p.groups()})}
q=esp.Plugin(o,'weaponbalance.esp'); b={q.key(f):(s,fl,q.data(fl,o_,z)) for s,f,fl,o_,z in q.records({s for s,_,_ in q.groups()})}
print(len(a),len(b),'changed',sorted(k for k in a if a[k]!=b.get(k))==sorted([*FIX,*SWAP]),sum(a[k]!=b.get(k) for k in a))
