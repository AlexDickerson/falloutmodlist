"""Where the form IDs sit in ARMO and OMOD fields."""
import struct

FORM={'PTRN','RNAM','KWDA','INRD','MO2S','MO4S','EITM','ETYP','YNAM','ZNAM','BAMT','TNAM','APPR','MNAM','LNAM','MODS'}
def u32(b,o=0): return struct.unpack_from('<I',b,o)[0]

def vmad(x):
    """Offsets of the form IDs in a script block (object format 2)."""
    out=[]; ver,fmt,n=struct.unpack_from('<hhH',x); at=6
    def s():
        nonlocal at
        at+=2+struct.unpack_from('<H',x,at)[0]
    def val(t):
        nonlocal at
        if t==1: out.append(at+4 if fmt==2 else at); at+=8
        elif t==2: s()
        elif t in(3,4): at+=4
        elif t==5: at+=1
        elif 11<=t<=15:
            c=u32(x,at); at+=4
            for _ in range(c): val(t-10)
        else: assert t==0,('script property type',t)
    for _ in range(n):
        s(); at+=1; q=struct.unpack_from('<H',x,at)[0]; at+=2
        for _ in range(q): s(); t=x[at]; at+=2; val(t)
    assert at==len(x),'script block not understood'
    return out

def forms(sig,s,x):
    if s in FORM: return range(0,len(x),4)
    if s=='MODL': return [0] if sig=='ARMO' else []
    if s=='DAMA': return range(0,len(x),8)
    if s=='VMAD': return vmad(x)
    if s=='OBTS':
        ni,np=struct.unpack_from('<II',x); at=16; kc=x[15]
        out=[at+4*i for i in range(kc)]; at+=4*kc+2
    elif s=='DATA' and sig=='OMOD':
        ni,np=struct.unpack_from('<II',x); n=u32(x,20)
        out=[16]+[24+4*i for i in range(n)]; at=24+4*n
        assert u32(x,at)==0,'attachment with an items list'; at+=4
    else: return []
    out+=[at+7*i for i in range(ni)]; at+=7*ni
    assert at+24*np==len(x)
    return out+[at+24*i+12 for i in range(np) if x[at+24*i] in(4,6)]
