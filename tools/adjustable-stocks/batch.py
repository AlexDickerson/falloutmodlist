"""Builds the length test mod for the "slides as is" stocks: shifted meshes, one light plugin, lengths.json.
Stats are copied from each stock's winning weapon mod; the new ones are free at the bench and have no loose item."""
import hashlib,json,os,struct,sys
from pathlib import Path
import numpy as np
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1]/'shared-attachments')]
from espio import *
from nifio import Nif
import nifcheck
exec(open(Path(__file__).with_name('analyse.py')).read().replace('import json,struct,sys,hashlib','import struct'))
OUT=Path('ready/Adjustable Stocks'); ESP='IronManAdjStocks.esp'
rows={r['id']:r for r in json.load(open('survey/models.json'))}
use=json.load(open('work/use.json'))
low_y=lambda limit: lambda n,lo,hi: lo<limit
named=lambda *s: lambda n,lo,hi: n.startswith(s)
# id: (travel toward the muzzle, which shapes move)
PLAN={17:(4.2,low_y(-20)),38:(2.9,named('Stock')),44:(3.7,named('Stock')),55:(3.8,low_y(-15)),58:(2.4,named('M4X_')),
 90:(3.2,low_y(-20)),99:(6.9,named('StockLight')),154:(3.0,named('Stock:','Bands')),156:(3.0,named('Stock:','Bands')),162:(3.4,named('Stock:','Bands')),
 164:(3.3,named('Stock:','Bands')),167:(2.2,named('Stock:','Bands')),168:(2.2,named('Stock:','Bands')),185:(2.8,named('M4SS')),186:(4.0,named('stock_ak12')),
 187:(4.4,named('M4SS')),205:(2.0,named('CTR')),215:(3.0,low_y(-15)),217:(3.8,named('AssaultRif')),222:(4.8,named('CTR')),233:(2.0,low_y(-20)),235:(3.2,named('CTR')),7:(None,None)}
DUPS={7:[6],38:[],44:[34],99:[100],154:[155],156:[157],162:[163],164:[165],167:[169],168:[170],205:[206],215:[216],217:[218],222:[223],233:[234],235:[236]}
NOT_BUILT={70:'no weapon mod in the load order uses it',73:'no weapon mod in the load order uses it',94:'no weapon mod in the load order uses it',
 124:'no weapon mod in the load order uses it',128:'no weapon mod in the load order uses it',129:'no weapon mod in the load order uses it',
 171:'no weapon mod in the load order uses it',178:'no weapon mod in the load order uses it',213:'PT-3: which of its many shapes slide, and how far, is not measured'}
def places(n):
    w={0:(np.eye(3),np.zeros(3),1.0)}; todo=[0]; par={}
    while todo:
        i=todo.pop()
        for c in n.kids(i):
            if not 0<=c<len(n.blk): continue
            t=n.blk[c][0]
            if 'TriShape' in t or t.endswith('Node'):
                w[c]=join(w[i],own(n,c)); par[c]=i
                if t.endswith('Node'): todo.append(c)
    return w,par
def shift(n,i,w,par,d):
    """moves one shape by d, given in the model's space"""
    skin,=struct.unpack_from('<i',n.blk[i][1],n.av(i)+4+52+4+16)
    if skin<0:
        R,_,s=w[par[i]]; n.move(i,tuple(R.T@d/s)); return
    b=n.blk[i][1]; p=n.av(i)+4+52+4; R,_,s=w[i]; l=R.T@d/s
    c=struct.unpack_from('<3f',b,p); struct.pack_into('<3f',b,p,*(np.array(c)+l))
    desc,tris,vs,size=struct.unpack_from('<QIHI',b,p+16+12); step=(desc&0xF)*4; full=(desc>>54)&1; q=p+16+12+18
    for k in range(vs):
        f='<3f' if full else '<3e'; v=struct.unpack_from(f,b,q+k*step); struct.pack_into(f,b,q+k*step,*(np.array(v)+l))
# shapes that hold a piece which must stay: only their loose parts that start behind this Y move
PARTS={90:-8}
def moved(i,c,v,n):
    """which points of the shape move"""
    if i not in PARTS: return np.ones(len(v),bool)
    d=n.blk[c][1]; p=n.av(c)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); q=p+18+vs*(desc&0xF)*4
    f=np.frombuffer(bytes(d[q:q+tris*6]),'<u2').reshape(-1,3).astype(int); mask=np.zeros(len(v),bool)
    for part in parts(v,f):
        k=np.unique(part)
        if v[k,1].min()<PARTS[i]: mask[k]=True
    return mask
def shift_points(n,i,w,d,mask):
    b=n.blk[i][1]; p=n.av(i)+4+52+4; R,_,s=w[i]; l=R.T@d/s
    desc,tris,vs,size=struct.unpack_from('<QIHI',b,p+16+12); step=(desc&0xF)*4; full=(desc>>54)&1; q=p+16+12+18; f='<3f' if full else '<3e'; pts=[]
    for k in range(vs):
        x=np.array(struct.unpack_from(f,b,q+k*step))
        if mask[k]: x=x+l; struct.pack_into(f,b,q+k*step,*x)
        pts.append(x)
    pts=np.array(pts); c=(pts.min(0)+pts.max(0))/2; struct.pack_into('<4f',b,p,*c,float(np.linalg.norm(pts-c,axis=1).max()))
def deltas(i):
    """per shape block, the full collapse move in model space"""
    n=Nif(open(f'survey/models/{i:03d}.nif','rb').read()); w,par=places(n)
    now={c:(n.name(c),v) for c,v in blocks(n,w)}
    out={}
    if i==7:     # the tube is slanted: take each part's move from the mod's own folded model
        m=Nif(open('survey/models/006.nif','rb').read()); wm,_=places(m); folded={}
        for c,v in blocks(m,wm): folded.setdefault(m.name(c),v)
        for c,(name,v) in now.items():
            d=folded[name].mean(0)-v.mean(0)
            if np.linalg.norm(d)>0.3: out[c]=d
        return out
    travel,sel=PLAN[i]
    for c,(name,v) in now.items():
        if sel(name,v[:,1].min(),v[:,1].max()): out[c]=np.array((0,travel,0))
    return out
def blocks(n,w):
    for c in w:
        if 'TriShape' in n.blk[c][0]:
            d=n.blk[c][1]; p=n.av(c)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p)
            if not vs or not size: continue
            step=(desc&0xF)*4; full=(desc>>54)&1
            a=np.frombuffer(bytes(d[p+18:p+18+vs*step]),np.uint8).reshape(vs,step)[:,:12 if full else 6].copy()
            g=w[c]; yield c,g[1]+g[2]*a.view('<f4' if full else '<f2').reshape(vs,3).astype(float)@g[0].T

# ---- records
files={f.lower():os.path.join(P,f) for f in os.listdir(P) if f.lower().endswith(('.esp','.esm','.esl'))}
order=[l.strip().lstrip('*') for l in open(P+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
active={l.strip()[1:].lower() for l in open(P+'/plugins.txt',encoding='utf-8-sig') if l.startswith('*')}
disp={o.lower():o for o in order}
omod={};cobj={}
for name in order:
    low=name.lower()
    if low not in files or (low not in active and not low.endswith('.esm')): continue
    ms=header(files[low])[1]
    def full(fid,ms=ms,name=name): i=fid>>24; return ((ms[i] if i<len(ms) else name).lower(),fid&0xffffff)
    for t,fid,fl,b in records(files[low],{'OMOD','COBJ'}):
        d=list(subs(b))
        if t=='OMOD': omod[full(fid)]=(d,full,fl)
        elif 'CNAM' in dict(d): cobj[full(fid)]=(d,full,full(struct.unpack('<I',dict(d)['CNAM'])[0]))
recipes={}
for d,full,target in cobj.values(): recipes.setdefault(target,(d,full))
masters=['fallout4.esm']
def walk(full,tag,v,put):
    """rewrites every form id in a subrecord with put((plugin, id))"""
    v=bytearray(v)
    def at(o):
        x,=struct.unpack_from('<I',v,o)
        if x: struct.pack_into('<I',v,o,put(full(x)))
    if tag=='DATA':
        inc,props=struct.unpack_from('<II',v,0); at(16); ns,=struct.unpack_from('<I',v,20)
        for i in range(ns): at(24+4*i)
        o=24+4*ns; items,=struct.unpack_from('<I',v,o); assert not items; o+=4
        for i in range(inc): at(o); o+=7
        assert o+24*props==len(v),(o,props,len(v))
        for i in range(props):
            if v[o] in (4,6): at(o+12)
            o+=24
    elif tag in ('MNAM','FNAM','MODS','LNAM','CNAM','BNAM'):
        for o in range(0,len(v),4): at(o)
    return bytes(v)
def note(k):
    if k[0] not in masters: masters.append(k[0])
    return 0
KEEP_O={'EDID','FULL','DESC','MODL','MODT','MODS','DATA','MNAM','FNAM','NAM1','LNAM'}
KEEP_C={'EDID','DESC','CNAM','INTV','BNAM','FNAM'}      # no components and no conditions: free
keys={int(i):[(k[0],k[1]) for k in v] for i,v in use.items()}
COPIES={'ironman/shared/furniture/mk18/mk18_stock.nif':167,'ironman/shared/furniture/mk18/mk18_stock_danieldefense.nif':154,
 'ironman/shared/furniture/mk18/mk18_stock_magpulctr.nif':156,'ironman/shared/furniture/mk18/mk18_stock_viper.nif':162,
 'ironman/shared/furniture/mk18/mk18_stock_vltor.nif':164,'ironman/shared/ak/zenit/stock_ak74m_stock_ak12.nif':217,
 'ironman/shared/ak/zenit/stock_akm_stock_ctr.nif':235}
copies=[(src,i,k) for src,i in COPIES.items() for k in sorted(omod) if dict(omod[k][0]).get('MODL',b'').rstrip(b'\0').decode('latin1').lower().replace('\\','/')==src]
def copy_move(i,src):
    """the copy's shapes that are the source stock's moving shapes, with the same moves"""
    n=Nif(open(f'survey/models/{i:03d}.nif','rb').read()); w,_=places(n); was=dict(blocks(n,w))
    m=Nif(open('server-meshes/'+src,'rb').read()); wm,_=places(m); theirs=dict(blocks(m,wm)); out={}
    for c,dv in deltas(i).items():
        twins=[b for b,v in theirs.items() if len(v)==len(was[c]) and np.abs((v-v.mean(0))-(was[c]-was[c].mean(0))).max()<0.05]
        assert len(twins)==1,(src,i,c,twins); out[twins[0]]=dv
    return out
jobs=[(i,keys[i][0],None) for i in sorted(PLAN,key=lambda i:(i!=222,i))]+[(i,k,src) for src,i,k in copies]
for i,key,src in jobs:
    d,full,fl=omod[key]
    for t,v in d:
        assert t in KEEP_O,(i,t)
        if t!='LNAM': walk(full,t,v,note)
    for t,v in recipes.get(key,([],None))[0]:
        if t in ('BNAM','FNAM'): walk(recipes[key][1],t,v,note)
    note(key)
pos={o.lower():n for n,o in enumerate(order)}
masters.sort(key=lambda m:(not m.endswith('.esm'),pos.get(m,0)))
assert len(masters)<254
own_index=len(masters)<<24
put=lambda k: (masters.index(k[0])<<24)|k[1]
sub=lambda t,v:t.encode()+struct.pack('<H',len(v))+v
z=lambda s:s.encode('cp1252')+b'\0'
record=lambda sig,form,flags,body: sig.encode()+struct.pack('<IIIIHH',len(body),flags,form,0,131,0)+body
omods=[];cobjs=[];groups=[];built=[];next_id=0x802;next_c=0x910
(OUT/'meshes/ironman/stocks').mkdir(parents=True,exist_ok=True)
written={}
for i,key,src in jobs:
    d,full,fl=omod[key]; base=dict(d)
    path=f'survey/models/{i:03d}.nif' if not src else 'server-meshes/'+src
    name=base['FULL'].rstrip(b'\0').decode('cp1252').replace(' (Unfolded)','')
    move=copy_move(i,src) if src else deltas(i); assert move,i
    travel=max(float(np.linalg.norm(x)) for x in move.values())
    lengths=[('Collapsed',1.0)]+([('Middle',0.5)] if travel>=2.5 else [])
    mods=[]
    for label,part in lengths:
        if i==222: oid,cid={'Middle':(0x800,0x900),'Collapsed':(0x801,0x901)}[label]
        else: oid,cid=next_id,next_c; next_id+=1; next_c+=1
        raw=open(path,'rb').read(); n=Nif(raw); assert n.out()==raw
        w,par=places(n)
        was=dict(blocks(n,w))
        for c,dv in move.items():
            if i in PARTS and not src: shift_points(n,c,w,dv*part,moved(i,c,was[c],n))
            else: shift(n,c,w,par,dv*part)
        end='mid' if label=='Middle' else 'collapsed'
        mesh=(f"shared_{Path(src).stem}_{end}.nif" if src else f"{Path(rows[i]['path']).stem}_{i}_{end}.nif").replace(' ','_')
        (OUT/'meshes/ironman/stocks'/mesh).write_bytes(n.out())
        body=b''
        for t,v in d:
            if t=='LNAM': continue
            if t=='EDID': v=z(f'IronMan_AdjStock_{i}_{label}'+(f'_{key[1]:04X}' if src else ''))
            elif t=='FULL': v=z(f'{name} ({label})')
            elif t=='MODL': v=z('ironman\\stocks\\'+mesh)
            else: v=walk(full,t,v,put)
            body+=sub(t,v)
        omods.append(record('OMOD',own_index|oid,fl&~0x40000,body))
        rd,rf=recipes.get(key,([('EDID',b''),('CNAM',b'\0\0\0\0'),('INTV',struct.pack('<I',1))],None))
        body=b''
        for t,v in rd:
            if t not in KEEP_C: continue
            if t=='EDID': v=z(f'co_IronMan_AdjStock_{i}_{label}'+(f'_{key[1]:04X}' if src else ''))
            elif t=='CNAM': v=struct.pack('<I',own_index|oid)
            elif t in ('BNAM','FNAM'): v=walk(rf,t,v,put)
            body+=sub(t,v)
        cobjs.append(record('COBJ',own_index|cid,0,body))
        mods.append((label,f'{ESP}|{oid:06X}',part,mesh))
    show=lambda k:f'{disp[k[0]]}|{k[1]:06X}'
    ext=('Extended',show(key))
    mid=[m for m in mods if m[0]=='Middle']
    group={'name':name,'mods':[{'mod':mods[0][1],'label':'Collapsed'}]+[{'mod':m[1],'label':'Middle'} for m in mid]+[{'mod':ext[1],'label':'Extended'}]}
    also=[] if src else [show(k) for j in DUPS.get(i,[]) for k in keys.get(j,[])]
    if also: group['also']=also
    groups.append(group); built.append((i,name,round(travel,1),[m[3] for m in mods],move,path,src))
def grup(sig,recs):
    b=b''.join(recs); return b'GRUP'+struct.pack('<I4sIII',len(b)+24,sig.encode(),0,0,0)+b
head=sub('HEDR',struct.pack('<fII',0.95,len(omods)+len(cobjs),next_c))+sub('CNAM',z('Iron Man'))+b''.join(sub('MAST',z(disp.get(m,m)))+sub('DATA',bytes(8)) for m in masters)
(OUT/ESP).write_bytes(b'TES4'+struct.pack('<IIIIHH',len(head),0x200,0,0,131,0)+head+grup('OMOD',omods)+grup('COBJ',cobjs))
Path('lengths.json').write_text('[\n'+',\n'.join(json.dumps(g) for g in groups)+'\n]\n')
# ---- checks
bad={str(p):x for p in OUT.rglob('*.nif') if (x:=nifcheck.faults(str(p)))}
wrong=[]
for i,name,travel,meshes,move,path,src in built:
    n=Nif(open(path,'rb').read()); w,_=places(n); was=dict(blocks(n,w))
    for mesh in meshes:
        part=0.5 if mesh.endswith('_mid.nif') else 1.0
        m=Nif((OUT/'meshes/ironman/stocks'/mesh).read_bytes()); wm,_=places(m)
        for c,v in blocks(m,wm):
            want=np.outer(moved(i,c,v,n) if not src else np.ones(len(v)),move[c]*part) if c in move else np.zeros(3)
            if np.abs(v-was[c]-want).max()>0.05: wrong.append((mesh,c,float(np.abs(v-was[c]-want).max())))
for t,fid,fl,b in records(str(OUT/ESP),{'OMOD','COBJ'}): list(subs(b))
Path('survey/built.json').write_text(json.dumps([[i,name,travel,meshes,sorted(move),path,src] for i,name,travel,meshes,move,path,src in built]))
print('stocks',len(built),'new weapon mods',len(omods),'masters',len(masters),'meshes',len(list(OUT.rglob('*.nif'))))
print('nifcheck faults',bad,'misplaced',wrong[:8])
print('esp md5',hashlib.md5((OUT/ESP).read_bytes()).hexdigest(),'lengths md5',hashlib.md5(Path('lengths.json').read_bytes()).hexdigest())
for i,name,travel,meshes,move,path,src in built:
    if src: print(i,name,travel,len(move),Path(src).stem)
