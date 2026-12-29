import struct,zlib,os,pickle,sys
from collections import Counter,defaultdict
WORK=os.environ.get('ATTACHMENT_WORK','/root/w')   # holds slim, str, pass and names
sys.path.insert(0,WORK)
from lib import subs
from omod import parse,prop
H=WORK+'/'
def st(name):
    r={}
    for e in('strings','dlstrings','ilstrings'):
        f=H+f'str/{name}_en.{e}'
        if not os.path.exists(f): continue
        b=open(f,'rb').read();n=struct.unpack_from('<I',b)[0];base=8+8*n
        for i in range(n):
            k,a=struct.unpack_from('<II',b,8+8*i);a+=base+(0 if e=='strings' else 4);r[k]=b[a:b.index(b'\0',a)]
    return r
def rd(path):
    b=open(path,'rb').read();sz,fl=struct.unpack_from('<II',b,4)
    ms=[v.rstrip(b'\0').decode('cp1252').lower() for t,v in subs(b[24:24+sz]) if t==b'MAST'];i=24+sz;out=[]
    while i<len(b):
        if b[i:i+4]==b'GRUP': i+=24;continue
        s,f,fid=struct.unpack_from('<III',b,i+4);d=b[i+24:i+24+s]
        if f&0x40000 and s>4:d=zlib.decompress(d[4:])
        out.append((b[i:i+4].decode(),fid,f,b[i:i+24],d));i+=24+s
    return fl,ms,out
def load(d=H+'slim'):
    c=H+'pass/db.pkl'
    if os.path.exists(c): return pickle.load(open(c,'rb'))
    files={f.lower():f for f in os.listdir(d)}
    act={l.strip()[1:].lower() for l in open(d+'/plugins.txt',encoding='utf-8-sig') if l[0]=='*'}
    base=['fallout4.esm','dlcrobot.esm','dlcworkshop01.esm','dlccoast.esm','dlcworkshop02.esm','dlcworkshop03.esm','dlcnukaworld.esm']
    lo=[l.strip().lower() for l in open(d+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
    res=[x for x in lo if x in act or x in base];print('missing',[x for x in res if x not in files],len(res))
    skip={l.strip().lower() for l in open(os.environ['SKIP_PLUGINS'],encoding='utf-8') if l.strip()} if os.environ.get('SKIP_PLUGINS') else set()   # mods about to be removed
    res=[x for x in res if x in files and x not in skip];info={};db={};S={}
    for p in res:
        fl,ms,rs=rd(d+'/'+files[p]);info[p]=(files[p],fl,ms)
        if fl&0x80: S[p]=st(p.rsplit('.',1)[0])
        for t,fid,f,raw,dd in rs:
            x=fid>>24;k=(ms[x] if x<len(ms) else p,fid&0xffffff)
            if k[0] in skip: continue
            db.setdefault(t,{}).setdefault(k,[]).append((p,raw,dd,f))
    r=(res,info,db,S);pickle.dump(r,open(c,'wb'));return r
res,info,db,S=load()
def key(p,fid):
    ms=info[p][2];x=fid>>24;return(ms[x] if x<len(ms) else p,fid&0xffffff)
def dec(b):
    try:return b.decode('utf-8')
    except: return b.decode('cp1252','replace')
def txt(p,b):
    if b is None:return ''
    if info[p][1]&0x80 and len(b)==4: return dec(S[p].get(struct.unpack('<I',b)[0],b''))
    return dec(b.rstrip(b'\0'))
def first(dd):
    s={}
    for t,x in subs(dd): s.setdefault(t.decode(),x)
    return s
def refs(p,b): return [key(p,x) for x in struct.unpack('<%dI'%(len(b)//4),b)]
_e={}
def ed(t,k):
    if (t,k) in _e:return _e[t,k]
    r=db.get(t,{}).get(k);v=f'?{k}'
    if r: v=first(r[-1][2]).get('EDID',b'').rstrip(b'\0').decode('cp1252')
    _e[t,k]=v;return v
kw=lambda k:ed('KYWD',k)
def obts(p,dd):
    out=[];nm='';
    for t,x in subs(dd):
        if t==b'FULL': nm=x
        if t==b'OBTS':
            ic,pc=struct.unpack_from('<II',x);kc=x[15];i=16+4*kc+2
            kws=refs(p,x[16:16+4*kc]);out.append(dict(addon=struct.unpack_from('<h',x,12)[0],default=x[14],kws=kws,inc=[key(p,struct.unpack_from('<I',x,i+7*j)[0]) for j in range(ic)],pc=pc,full=nm))
    return out
W={}
for k,v in db['WEAP'].items():
    p,raw,dd,f=v[-1]
    if f&0x20: continue
    s=first(dd);d=s.get('DNAM')
    if not d:continue
    W[k]=dict(ed=s['EDID'].rstrip(b'\0').decode('cp1252'),full=txt(p,s.get('FULL')),p=p,anim=d[54],flags=struct.unpack_from('<I',d,48)[0],kw=set(refs(p,s.get('KWDA',b''))),slots=refs(p,s.get('APPR',b'')),ob=obts(p,dd),cnam=key(p,struct.unpack('<I',s['CNAM'])[0]) if 'CNAM' in s else None)
M=defaultdict(set)
for k,w in W.items():
    for x in w['kw']:M[x].add(k)
O={}
for k,v in db['OMOD'].items():
    p,raw,dd,f=v[-1]
    if f&0x20:continue
    r=parse(dd)
    if r['ft']!=b'WEAP':continue
    s=first(dd);mk=refs(p,s.get('MNAM',b''));ws=set()
    for m in mk: ws|=M.get(m,set())
    O[k]=dict(ed=s.get('EDID',b'').rstrip(b'\0').decode('cp1252'),full=txt(p,s.get('FULL')),desc=txt(p,s.get('DESC')),p=p,ap=key(p,r['ap']),apn=kw(key(p,r['ap'])),slots=[key(p,x) for x in r['slots']],mk=mk,ws=ws,pr=[prop(x) for x in r['pr']],inc=[key(p,i[0]) for i in r['inc']],fl=f,model=s.get('MODL',b'').rstrip(b'\0').decode('cp1252'),lnam=key(p,struct.unpack('<I',s['LNAM'])[0]) if 'LNAM' in s else None,plugins=[e[0] for e in v],mods='MODS' in s,r=r)
C=defaultdict(list)
for k,v in db['COBJ'].items():
    p,raw,dd,f=v[-1]
    if f&0x20:continue
    s=first(dd);c=s.get('CNAM')
    if c:
        c=key(p,struct.unpack('<I',c)[0])
        if c in O:C[c].append((k,key(p,struct.unpack('<I',s['BNAM'])[0]) if 'BNAM' in s else None))
used=defaultdict(set)
for w,x in W.items():
    for o in x['ob']:
        for i in o['inc']: used[i].add(w)
incby=defaultdict(set)
for k,o in O.items():
    for i in o['inc']: incby[i].add(k)
LV=defaultdict(set)
for t in('LVLI','CONT','NPC_','FLST'):
    for k,v in db[t].items():
        p,raw,dd,f=v[-1]
        for a,x in subs(dd):
            if a==b'LVLO': LV[key(p,struct.unpack_from('<I',x,4)[0])].add((t,k))
            elif a==b'CNTO':LV[key(p,struct.unpack_from('<I',x)[0])].add((t,k))
            elif a==b'LNAM' and t=='FLST':LV[key(p,struct.unpack('<I',x)[0])].add((t,k))
