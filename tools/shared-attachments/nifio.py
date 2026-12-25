"""Minimal Fallout 4 nif reader/writer: blocks are kept as bytes, only what is changed is rewritten."""
import struct
class Nif:
    def __init__(s,d):
        p=d.index(b'\n')+1; s.top=d[:p]; s.ver,s.endian,s.user,n,s.bs=struct.unpack_from('<IBIII',d,p); p+=17
        q=p
        for _ in range(3 if s.bs<130 else 3): p+=1+d[p]
        if s.bs>=130: p+=1+d[p]       # max file path
        # layout for stream 130: author, (int), process script... checked by round trip
        s.info=d[q:p]
        nt,=struct.unpack_from('<H',d,p); p+=2; T=[]
        for _ in range(nt): l,=struct.unpack_from('<I',d,p); T.append(d[p+4:p+4+l].decode('latin1')); p+=4+l
        ix=struct.unpack_from('<%dH'%n,d,p); p+=2*n; sz=struct.unpack_from('<%dI'%n,d,p); p+=4*n
        ns,s.maxs=struct.unpack_from('<II',d,p); p+=8; s.str=[]
        for _ in range(ns): l,=struct.unpack_from('<I',d,p); s.str.append(d[p+4:p+4+l]); p+=4+l
        ng,=struct.unpack_from('<I',d,p); s.groups=d[p:p+4+4*ng]; p+=4+4*ng
        s.blk=[]; 
        for i,z in zip(ix,sz): s.blk.append([T[i&0x7fff],bytearray(d[p:p+z])]); p+=z
        s.types=T; s.foot=d[p:]
    def out(s):
        T=list(s.types)
        for b in s.blk:
            if b[0] not in T: T.append(b[0])
        o=s.top+struct.pack('<IBIII',s.ver,s.endian,s.user,len(s.blk),s.bs)+s.info+struct.pack('<H',len(T))
        for t in T: o+=struct.pack('<I',len(t))+t.encode('latin1')
        o+=b''.join(struct.pack('<H',T.index(b[0])) for b in s.blk)+b''.join(struct.pack('<I',len(b[1])) for b in s.blk)
        o+=struct.pack('<II',len(s.str),max([len(x) for x in s.str]+[0]))+b''.join(struct.pack('<I',len(x))+x for x in s.str)+s.groups
        return o+b''.join(bytes(b[1]) for b in s.blk)+s.foot
    def sid(s,t):
        t=t.encode('latin1')
        if t not in s.str: s.str.append(t)
        return s.str.index(t)
    def name(s,i): n,=struct.unpack_from('<i',s.blk[i][1]); return s.str[n].decode('latin1') if 0<=n<len(s.str) else ''
    def find(s,t): return [i for i,b in enumerate(s.blk) if b[0]==t]
    def add_parents(s,new):
        """new: [(bone, name, quaternion, position, scale)] added to the connect points"""
        i=s.find('BSConnectPoint::Parents')[0]; d=s.blk[i][1]; n,=struct.unpack_from('<I',d,4)   # some models have two such blocks
        struct.pack_into('<I',d,4,n+len(new))
        for bone,name,q,t,sc in new:
            for x in(bone,name): x=x.encode('latin1'); d+=struct.pack('<I',len(x))+x
            d+=struct.pack('<8f',*q,*t,sc)
    def parents(s):
        out=[]
        for i in s.find('BSConnectPoint::Parents'):
            d=s.blk[i][1]; n,=struct.unpack_from('<I',d,4); p=8
            for _ in range(n):
                w=[]
                for _ in range(2): l,=struct.unpack_from('<I',d,p); w.append(d[p+4:p+4+l].decode('latin1')); p+=4+l
                v=struct.unpack_from('<8f',d,p); p+=32; out.append((*w,v[:4],v[4:7],v[7]))
            assert p==len(d)
        assert out; return out
    def set_child(s,name):
        i,=s.find('BSConnectPoint::Children'); d=s.blk[i][1]; x=name.encode()
        s.blk[i][1]=d[:5]+struct.pack('<II',1,len(x))+x
    def av(s,i):
        """offset of the flags of a node or shape"""
        n,=struct.unpack_from('<I',s.blk[i][1],4); return 8+4*n+4
    def hide(s,pred):
        out=[]
        for i,b in enumerate(s.blk):
            if 'TriShape' in b[0] and pred(s.name(i)):
                o=s.av(i); f,=struct.unpack_from('<I',b[1],o); struct.pack_into('<I',b[1],o,f|1); out.append(s.name(i))
        return out
    def move(s,i,v):
        o=s.av(i)+4; d=s.blk[i][1]; t=struct.unpack_from('<3f',d,o); struct.pack_into('<3f',d,o,*(a+b for a,b in zip(t,v)))
    def kids(s,i):
        d=s.blk[i][1]; p=s.av(i)+4+52+4; n,=struct.unpack_from('<I',d,p); return list(struct.unpack_from('<%di'%n,d,p+4))
