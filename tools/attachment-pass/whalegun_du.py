"""Takes the Whalegun DU rounds out of installed copies (ALE-323): empties the 4 recipes in IronManAttachments
and swaps the rounds for armor-piercing in the M20A1 builds of IronManGunNames and WeaponBalance."""
import struct,sys,os,zlib,hashlib
# usage: whalegun_du.py OUTDIR IronManAttachments.esp IronManGunNames.esp WeaponBalance.esp
RECIPES={0x6E4:'co_mod_Whalegun_AmmoSTD_DU_Extra',0x6E5:'co_mod_Whalegun_AmmoSTD_DU_Long',0x6E6:'co_mod_Whalegun_AmmoSTD_DU_Short',0x6E7:'co_mod_Whalegun_AmmoSTD_DU_Stub'}
SWAP={0x6E0:0x519,0x6E1:0x51A,0x6E2:0x51B,0x6E3:0x51C}   # DU -> armor-piercing, same barrel length
def masters(d):
    n=struct.unpack_from('<I',d,4)[0];i=24;m=[]
    while i<24+n:
        s=d[i:i+4];l=struct.unpack_from('<H',d,i+4)[0]
        if s==b'MAST': m.append(d[i+6:i+6+l-1].decode().lower())
        i+=6+l
    return m
def records(d,a,b,path=()):
    while a<b:
        s=d[a:a+4];n=struct.unpack_from('<I',d,a+4)[0]
        if s==b'GRUP': yield from records(d,a+24,a+n,path+(a,)); a+=n
        else: yield s,a,n,path; a+=24+n
def sub(t,b): return t+struct.pack('<H',len(b))+b
def swap(data,w):
    d=bytearray(data);done=[]
    for s,a,n,_ in records(d,0,len(d)):
        if s!=b'WEAP' or struct.unpack_from('<I',d,a+12)[0]!=(w<<24|0x3EE): continue
        assert not struct.unpack_from('<I',d,a+8)[0]&0x40000,'compressed'
        i=a+24
        while i<a+24+n:
            t=bytes(d[i:i+4]);l=struct.unpack_from('<H',d,i+4)[0];assert t!=b'XXXX'
            if t==b'OBTS':
                for o,r in SWAP.items():
                    old=struct.pack('<I',w<<24|o);j=d.find(old,i+6,i+6+l)
                    while j>=0:
                        d[j:j+4]=struct.pack('<I',w<<24|r);done.append(hex(o));j=d.find(old,j+4,i+6+l)
            i+=6+l
    return bytes(d),done
def recipes(data,w):
    d=bytearray(data);cobj=[x for x in records(d,0,len(d)) if x[0]==b'COBJ']
    have={struct.unpack_from('<I',d,a+12)[0] for _,a,_,_ in cobj}
    assert not have&{w<<24|i for i in RECIPES},'DU recipe already overridden'
    _,a,n,path=cobj[-1];assert len(path)==1
    head=d[a+16:a+24];new=b''
    for i,e in RECIPES.items():
        body=sub(b'EDID',e.encode()+b'\0')+sub(b'CNAM',b'\0'*4)+sub(b'INTV',struct.pack('<I',1))
        new+=b'COBJ'+struct.pack('<III',len(body),0,w<<24|i)+head+body
    g=path[0];size=struct.unpack_from('<I',d,g+4)[0]
    d[g+size:g+size]=new;struct.pack_into('<I',d,g+4,size+len(new))
    assert d[24:28]==b'HEDR';c=struct.unpack_from('<I',d,34)[0];struct.pack_into('<I',d,34,c+len(RECIPES))
    return bytes(d)
out,att,names,wb=sys.argv[1:5];os.makedirs(out,exist_ok=True)
for p in (att,names,wb):
    d=open(p,'rb').read();m=masters(d);w=m.index('t6m_whalegun.esp')
    if p==att: new=recipes(d,w);note='4 recipes emptied'
    else: new,done=swap(d,w);note='template rounds swapped: %s'%done
    list(records(new,0,len(new)))
    q=os.path.join(out,os.path.basename(p));assert os.path.abspath(q)!=os.path.abspath(p)
    open(q,'wb').write(new)
    print(os.path.basename(p),hashlib.md5(d).hexdigest()[:8],'->',hashlib.md5(new).hexdigest()[:8],len(d),'->',len(new),note)
