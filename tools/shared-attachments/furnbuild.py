"""Shared stocks, pistol grips, foregrips and rail devices: every part is moved to a common origin, and every gun gets a
connect point there. Also writes IronManSharedFurniture.esp."""
from furnplan import *
import meshes, magswap
from meshes import FILES,put,Nif
from magswap import places,bring,grow,join,inv
STEP={MK:(-1.6,.5),RU:(-1.6,.6),TA:(-1.85,.7),M2:(-1.0,.3),SR:(-1.2,0.),CO:(-1.9,1.9)}
HOSTAT={}   # (gun, kind) -> (native point, place in the gun's space)
def own_(p,rx,t,a=None): return part(p,rx,t,a)
for p,v in TUBEH.items(): HOSTAT[p,'Stock']=('p-grip',v)
for p in STEP: HOSTAT[p,'PGrip']=('p-modpistolgrip',(GRIPX[p],*STEP[p]))
low=lambda p: 'p-modhbraillower' if p==HB else 'p-modraillower'
MID={MK:.28,RU:.27,TA:.27,HB:.27,M1:.5,M2:.5,M3:.43,SR:.5,CO:.5,WZ:.48}
for p,rx in HOSTV.items(): HOSTAT[p,'FgV']=(low(p),(MID[p],post(part(p,rx,'lower')[1],RIDGE[p])[1],RIDGE[p]))
for p,rx in HOSTA.items(): HOSTAT[p,'FgA']=(low(p),(MID[p],whole(part(p,rx,'lower')[1])[1],RIDGE[p]))
for p,rx in HOSTR.items():
    k,m,v=part(p,rx,'upper' if p==M2 else 'side','Right' if p in(MK,RU,HB,TA) else None); y=v[3][0][1]/2+v[3][1][1]/2 if v[3] else whole(m)[1]
    HOSTAT[p,'DevR']=({HB:'p-modhbrailright',M2:'p-modrailupper',SR:'p-modrailupper',XP:'p-underbarrelnv'}.get(p,'p-modrailright'),(SIDE[p][0],y,SIDE[p][2]))
for p,rx in HOSTL.items(): HOSTAT[p,'DevL']=('p-modhbrailleft' if p==HB else 'p-modrailleft',(SIDE[p][1],whole(part(p,rx,'side','Left')[1])[1],SIDE[p][2]))
for p,rx in HOSTU.items(): HOSTAT[p,'DevU']=('p-modhbrailupper' if p==HB else 'p-modrailupper',({M1:.45,M3:.4}.get(p,.27),whole(part(p,rx,'upper')[1])[1],TOP[p]))
def raw(m): return FILES[m][0] if m in FILES else open(RAW+m,'rb').read()
def wrap(n,t,s=1.,r=None):
    """hangs everything under the first node on a new node, moved by t"""
    d=n.blk[0][1]; o=n.av(0)+4+52+4; c,=struct.unpack_from('<I',d,o); kids=bytes(d[o+4:o+4+4*c]); rest=d[o+4+4*c:]
    new=struct.pack('<iIiI',n.sid('IM_Moved'),0,-1,14)+struct.pack('<13f',*t,*(np.eye(3) if r is None else r).reshape(-1),s)+struct.pack('<iI',-1,c)+kids
    n.blk.append(['NiNode',bytearray(new)]); n.blk[0][1]=d[:o]+struct.pack('<Ii',1,len(n.blk)-1)+rest
NEWF={}
def move(kind,p,k,m,origin,child):
    if (kind,k) in NEWF: return NEWF[kind,k]
    n=Nif(open(RAW+m,'rb').read()); wrap(n,[-float(x) for x in origin]); n.set_child('C-IM_'+child); new='meshes/ironman/shared/furniture/%s/%s'%(p.replace(' ','_').replace('.esp',''),m.split('/')[-1]); assert new not in FILES,new
    put(new,n,m); NEWF[kind,k]=new; return new
SINK={TA:.2,HB:.2}  # these sit shallower on their own guns than the others do
DON={}  # kind -> [(part, model, regex of the same thing)]
def parts():
    for kind,L,t,a in(('Stock',STOCKS,'stock',None),('PGrip',GRIPS,'pistol',None),('FgV',VERT,'lower',None),('FgA',ANGL,'lower',None),('DevR',RIGHT,'side','Right'),('DevL',LEFT,'side','Left'),('DevU',UPPER,'upper',None)):
        for p,rx,same in L:
            k,m,_=part(p,rx,t,a); q=whole(m)
            o={'Stock':lambda:(TUBED[p][0],FRONT.get(rx,TUBED[p][1]),TUBED[p][2]),'PGrip':lambda:(GRIPX[p],*STEP[p]),'FgV':lambda:(q[0] if p!=M2 else MID[p],post(m,RIDGE[p])[1],RIDGE[p]-SINK.get(p,0)),'FgA':lambda:(MID[p],q[1],RIDGE[p]-SINK.get(p,0)),
               'DevR':lambda:(SIDE[p][0]+SINK.get(p,0),q[1],SIDE[p][2]),'DevL':lambda:(SIDE[p][1]-SINK.get(p,0),q[1],SIDE[p][2]),'DevU':lambda:(.27,q[1],TOP[p])}[kind]()
            DON.setdefault(kind,[]).append((k,move(kind,p,k,m,o,kind),same,o,m))
def quat(r):
    w=np.sqrt(max(0,1+np.trace(r)))/2
    if w>.05: q=(w,(r[2,1]-r[1,2])/(4*w),(r[0,2]-r[2,0])/(4*w),(r[1,0]-r[0,1])/(4*w))
    else: raise Exception('half turn')
    assert abs(aim.assemble.turn(*q)-r).max()<1e-4; return tuple(float(x) for x in q)
def hostpoints():
    todo=defaultdict(list); 
    for (p,kind),(pt,to) in HOSTAT.items():
        rel=None
        for w in reps(p):
            if rel is not None:
                for m in modelsof(w,pt): todo[m].append((pt,kind,rel))
                continue
            ps=[x for x in default(w) if O[x]['model']]; b=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps]); at=b[1].get(pt)
            if at is None and p==HB: at=(np.eye(3),np.zeros(3),1.)
            assert at is not None,(p,pt); assert abs(at[2]-1)<1e-3,(p,pt,at); rel=join(inv(at),(np.eye(3),np.array(to,float),1.))
            for m in modelsof(w,pt):
                todo[m].append((pt,kind,rel))
    for m,l in todo.items():
        n=Nif(raw(m)); have=n.parents(); new=[]
        for pt,kind,d in l:
            if any(x[0]==kind for x in new) or any(x[1]=='P-IM_'+kind for x in have): continue
            c=[x for x in have if x[1].lower()==pt]; assert len(c)==1 and abs(c[0][4]-1)<1e-3,(m,pt,c); at=join((aim.assemble.turn(*c[0][2]),np.array(c[0][3]),1.),d)
            new.append((kind,(c[0][0],'P-IM_'+kind,quat(at[0]),tuple(float(a) for a in at[1]),1.)))
        n.add_parents([x[1] for x in new]); put(m,n,m)
    return todo
MK12={}
def mk12():
    """the Mk 12's stock part also holds the grip, so shared stocks are hung on its bare tube"""
    k0=part(XP,'Removed','stock'); host=k0[1]
    for k,new,same,o,m in DON['Stock']:
        if k[0]==XP or same and any(re.search(same,re.sub(r'^\[[^\]]*\] ','',O[x]['full'])) for w in reps(XP) for x in FIT[w] if x in C and kind(O[x]['apn'])=='stock'): continue
        a=Nif(open(RAW+host,'rb').read()); b=Nif(open(RAW+m,'rb').read()); wb,pb=places(b); wa,_=places(a); sh=[i for i in pb if 'TriShape' in b.blk[i][0]]
        t=(np.eye(3),np.array([0,.0,-.21])-np.array(o),1.); grow(a,0,[bring(a,b,i,join(t,wb[i])) for i in sh]); f='meshes/ironman/shared/furniture/mk12/%s_%s'%(k[0].split('.')[0],m.split('/')[-1]); put(f,a,host); MK12[k]=f
def allmodels():
    parts(); h=hostpoints(); mk12(); return h
if __name__=='__main__':
    n0=len(FILES); h=allmodels(); print('host models',len(h),'files',n0,len(FILES),{k:len(v) for k,v in DON.items()}); meshes.write()
