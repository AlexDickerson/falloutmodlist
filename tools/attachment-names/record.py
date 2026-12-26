"""Writes copies of part (OMOD) and loose item (MISC) records; taken from tools/attachment-pass/build3.py."""
import struct
from t1 import *
REFS=set()
class Rm:
    ix=None
    def __call__(s,k):
        if s.ix is None: REFS.add(k[0]);return 0
        return (s.ix[k[0]]<<24)|k[1]
R=Rm()
def P4(k): return struct.pack('<I',R(k))
def m4(p,b): return b if b==b'\0\0\0\0' or len(b)!=4 else P4(key(p,struct.unpack('<I',b)[0]))
def arr(p,b): return b''.join(m4(p,b[i:i+4]) for i in range(0,len(b),4))
def pairs(p,b): return b''.join(m4(p,b[i:i+4])+b[i+4:i+8] for i in range(0,len(b),8))
def sub(t,x): return (t if isinstance(t,bytes) else t.encode())+struct.pack('<H',len(x))+x if len(x)<65536 else b'XXXX'+struct.pack('<HI',4,len(x))+t+b'\0\0'+x
def rawtext(p,b):
    if info[p][1]&0x80 and len(b)==4: return S[p].get(struct.unpack('<I',b)[0],b'')
    return b.rstrip(b'\0')
def props(k):  # list of (plugin, raw24)
    return [(O[k]['p'],x) for x in O[k]['r']['pr']]
def pid(x): return struct.unpack_from('<H',x,8)[0]
def packprop(p,x): return x[:12]+(m4(p,x[12:16]) if x[0] in(4,6) else x[12:16])+x[16:]
def omod(k,pl,full=None,desc=None,lnam=None,edid=None,mnam=None):
    p,raw,dd,f=db['OMOD'][k][-1];out=b''
    for t,x in subs(dd):
        if t==b'FULL': x=(full.encode() if full else rawtext(p,x))+b'\0'
        elif t==b'DESC': x=(desc.encode() if desc else rawtext(p,x))+b'\0'
        elif t==b'EDID' and edid: x=edid.encode()+b'\0'
        elif t==b'LNAM': x=P4(lnam) if lnam else m4(p,x)
        elif t in(b'MNAM',b'FNAM',b'MODS'): x=arr(p,x)
        elif t==b'DATA':
            r=O[k]['r'];n=len(r['slots']);y=struct.pack('<II',len(r['inc']),len(pl))+x[8:16]+m4(p,x[16:20])+x[20:24]
            y+=b''.join(m4(p,x[24+4*i:28+4*i]) for i in range(n));i=24+4*n;j=i+4+8*r['k'];y+=x[i:j]
            for _ in r['inc']: y+=m4(p,x[j:j+4])+x[j+4:j+7];j+=7
            for q in pl:
                if len(q)==3: y+=q[1].replace(b'KEYW',P4(q[2]))
                else: y+=packprop(*q)
            x=y
        elif t not in(b'EDID',b'MODL',b'MODT',b'NAM1',b'FLTR',b'MODC',b'MODF'): raise Exception((t,O[k]['ed']))
        out+=sub(t,x)
    if full and not any(t==b'FULL' for t,_ in subs(dd)):  # keep field order: after EDID
        a=6+struct.unpack_from('<H',out,4)[0];out=out[:a]+sub(b'FULL',full.encode()+b'\0')+out[a:]
    if lnam and not any(t==b'LNAM' for t,_ in subs(dd)): raise Exception('no LNAM')
    return raw,f,out
def misc(k,full,edid=None):
    p,raw,dd,f=db['MISC'][k][-1];out=b''
    for t,x in subs(dd):
        if t==b'FULL': x=full.encode()+b'\0'
        elif t==b'EDID' and edid: x=edid.encode()+b'\0'
        elif t in(b'PTRN',b'YNAM',b'ZNAM',b'MODS',b'ETYP'): x=m4(p,x)
        elif t==b'KWDA': x=arr(p,x)
        elif t in(b'CVPA',): x=pairs(p,x)
        elif t==b'FIMD': x=m4(p,x)
        elif t not in(b'EDID',b'OBND',b'MODL',b'MODT',b'MODC',b'MODF',b'KSIZ',b'DATA',b'CDIX',b'ICON',b'MICO',b'XXXX'): raise Exception((t,edid or k))
        out+=sub(t,x)
    return raw,f,out
