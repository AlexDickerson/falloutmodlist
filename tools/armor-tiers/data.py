"""Winning copy of every record, read with the plugin reader of tools/outfits."""
import sys,os,struct,re,collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'outfits'))
import esp
from esp import subs
OWN=set(os.environ.get('SKIP','ironmanarmortiers.esp').lower().split(','))
P=os.environ['PLUGINS']      # folder with every active plugin, plugins.txt and strings/*_en.strings
ps,miss=esp.load_order(None,P,None,skip=OWN,copy=P)
print('plugins',len(ps),'missing',miss,file=sys.stderr)
SD=os.path.join(P,'strings','')
import glob
for p in ps:
    if p.localized:
        f=SD+p.name.rsplit('.',1)[0]+'_en.strings'
        if os.path.exists(f): p.strings=esp.string_table(open(f,'rb').read(),False)
        else: print('nostr',p.name,file=sys.stderr)
order={p.name:i for i,p in enumerate(ps)}
byname={p.name:p for p in ps}
rec={}   # key -> (sig, plugin, flags, off,size)
hist=collections.defaultdict(list)
for p in ps:
    for sig,pos,size in p.groups():
        for r in p.walk(pos+24,pos+size):
            if r[0]=='GRUP': continue
            k=p.key(r[1]); rec[k]=(r[0],p,r[2],r[3],r[4]); hist[k].append(p.name)
_c={}
def S(k):
    if k not in _c:
        s,p,fl,o,z=rec[k]; _c[k]=list(subs(p.data(fl,o,z)))
    return _c[k]
def G(k,t): return [v for s,v in S(k) if s==t]
def u32(b,o=0): return struct.unpack_from('<I',b,o)[0]
def edid(k):
    if not isinstance(k,tuple): return str(k)
    if k not in rec: return '?%s:%06X'%k
    v=G(k,'EDID'); return v[0].rstrip(b'\0').decode('cp1252') if v else ''
def full(k):
    v=G(k,'FULL'); return rec[k][1].text(v[0]) if v else ''
def pl(k): return rec[k][1]
def keys(k,t):
    return [pl(k).key(u32(v,i)) for v in G(k,t) for i in range(0,len(v)-3,4)]
by=collections.defaultdict(list)
for k,v in rec.items(): by[v[0]].append(k)
RATING,WEIGHT,VALUE,RESIST=6,4,5,9
PN={0:'Enchantments',1:'BashImpact',2:'BlockMat',3:'Keywords',4:'Weight',5:'Value',6:'Rating',7:'AddonIndex',8:'BodyPart',9:'DamageTypes',10:'ActorValues',11:'Health',12:'Color',13:'Swap'}
def props(p,raw,at,n):
    out=[]
    for _ in range(n):
        kind,how,prop=raw[at],raw[at+4],struct.unpack_from('<H',raw,at+8)[0]
        a,b=raw[at+12:at+16],raw[at+16:at+20]
        v1=p.key(u32(a)) if kind in(4,6) else round(struct.unpack('<f' if kind==1 else '<i',a)[0],3)
        v2=round(struct.unpack('<f' if kind in(1,6) else '<i',b)[0],3)
        out.append((prop,how,v1,v2,at)); at+=24
    return out
def attach(k):
    p,raw=pl(k),G(k,'DATA')[0]
    ni,np=struct.unpack_from('<II',raw); at=24+4*u32(raw,20); at+=4+8*u32(raw,at)
    inc=[p.key(u32(raw,at+7*i)) for i in range(ni)]
    return p.key(u32(raw,16)),inc,props(p,raw,at+7*ni,np)
def combos(k):
    p=pl(k);out=[]
    for v in G(k,'OBTS'):
        ni,np=struct.unpack_from('<II',v);at=18+4*v[15]
        out.append((v[14],[p.key(u32(v,at+7*i)) for i in range(ni)],props(p,v,at+7*ni,np)))
    return out
def slots(k):
    v=G(k,'BOD2') or G(k,'BODT'); m=u32(v[0]) if v else 0
    return {30+i for i in range(32) if m>>i&1}
def isarm(k): return G(k,'DATA')[0][10:14]==b'ARMO' or b'ARMO' in G(k,'DATA')[0][8:16]
def allprops(m,seen=()):
    if m in seen or m not in rec or rec[m][0]!='OMOD': return []
    a=attach(m); out=list(a[2])
    inc=a[1][:1] if rec[m][2]&0x80 else a[1]
    for i in inc: out+=allprops(i,seen+(m,))
    return out
def rate(k):
    f=G(k,'FNAM'); return struct.unpack_from('<H',f[0])[0] if f else 0
def dama(k):
    d={};p=pl(k)
    for v in G(k,'DAMA'):
        for i in range(0,len(v),8): d[p.key(u32(v,i))]=u32(v,i+4)
    return d
AV={}
for k in by['AVIF']: AV[edid(k)]=k
DR=('fallout4.esm',0x2E3) 
HP=('fallout4.esm',0x2D4)
def prps(k):
    p=pl(k); d={}
    for v in G(k,'PRPS'):
        for i in range(0,len(v)-7,8): d[p.key(u32(v,i))]=struct.unpack_from('<f',v,i+4)[0]
    return d
NM={2:'traits'}
def acbs(k):
    a=G(k,'ACBS')[0]; return struct.unpack_from('<I',a)[0], struct.unpack_from('<H',a,14)[0], struct.unpack_from('<h',a,8)[0]
