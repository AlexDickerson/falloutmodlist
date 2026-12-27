"""Writes the changed models: more connect points on the guns, renamed connect points on the shared parts."""
from shared import *
from nifio import Nif
import os,pickle,shutil,zipfile,cm,nat,flat
RAW='/tmp/raw/'; OUT='/tmp/mod/'
raw=lambda m: open(RAW+m,'rb').read()
FILES={}  # path -> (bytes, source path)
# materials a mod's own mesh points at but does not ship
MATFIX={rb'materials\Weapons\Fafny stash\SIG Sauer Attachments\Illusion9.BGSM':rb'materials\Weapons\Fafny stash\SIG Sauer P320\Muzzle\Illusion9.BGSM'}
def put(path,n,src): n.str=[MATFIX.get(x,x) for x in n.str]; FILES[path]=(n.out(),src)
def world(m,pt):
    """bone, own place and world place of a connect point of one model"""
    y=mo(m); p=next(p for p in y[1] if p[1].lower()==pt); b=y[3].get(p[0],aim.assemble.EYE); w=aim.assemble.join(b,p[2]); return p,b,w
def points(m,pt,to,spaces,pre):
    """connect points that put a part made in another gun's space at `to` in this gun's space. to is relative to pt's place"""
    n=Nif(raw(m)); have=[x for x in n.parents() if x[1].lower()==pt]; assert len(have)==1,(m,pt,len(have)); bone,_,q,t,sc=have[0]
    assert max(abs(np.array(q)-np.array([1,0,0,0])))<2e-3,(m,q)
    n.add_parents([(bone,'P-IM_%s_%s'%(pre,s),(1.,0.,0.,0.),tuple(float(a+b-k*c) for a,b,c in zip(t,to,o)),k) for s,(k,o) in spaces.items()]); return n
SP={v[0]:(v[1],v[2]) for v in SPACE.values()}; MSP={k:(1.,v) for k,v in MSPACE.items()}
# several receivers of one gun can carry both rail and thread points, so changes add up per file
edits={}
def edit(m,pt,to,sp,pre):
    n=edits.get(m) or Nif(raw(m)); bone,_,q,t,sc=next(x for x in n.parents() if x[1].lower()==pt)
    assert abs(abs(q[0])-1)<1e-3 or not pre,(m,q)
    if any(x[1].startswith('P-IM_'+pre) for x in n.parents()): return
    n.add_parents([(bone,'P-IM_%s_%s'%(pre,s),(1.,0.,0.,0.),tuple(float(a+b-k*c) for a,b,c in zip(t,to,o)),k) for s,(k,o) in sp.items()]); edits[m]=n
SLOTMODELS=defaultdict(set)
apname={O[k]['ap']:O[k]['apn'] for k in O}
for (g,a),r in RAIL.items():
    for w in reps(g):
        for m,ks in modelsof(w,'p-scope').items():
            sl={apname.get(s) for k in ks for s in O[k]['slots']}
            if g=='mwiistango25.esp':
                if 'comb' not in m: continue
                want_='comblgt' in m
                if (a.endswith('ScopeI'))!=want_: continue
            elif g=='wzxm4.esp' and a not in sl: continue
            nat_=np.array(world(m,'p-scope')[2][1]); base_=0 if g!='combinedarmsexpack.esp' else nat_
            SLOTMODELS[g,a].add(m)
            edit(m,'p-scope',np.array(r)-(base_ if g=='combinedarmsexpack.esp' else 0)-np.array([0,0,flat.OLD if a=='ap_M16_WZXM4_Scope' else .76 if a.endswith('ScopeI') else 0]),SP,'Rail')
THREAD['mwr_m4a1.esp']=(-.08,41.2,6.83); SUPONLY.add('mwr_m4a1.esp')
for g,e in THREAD.items():
    for w in reps(g):
        for pt in('p-muzzle','p-brake'):
            for m in modelsof(w,pt):
                if g=='mwr_m4a1.esp' and 'body' not in m: continue
                edit(m,pt,e,MSP,'Thread'); SLOTMODELS[g,'muzzle'].add(m)
for m,n in edits.items(): put(m,n,m)
# M16 pattern receivers: a flat top in place of the carry handle, which becomes part of the Ironsights
FLAT={flat.B+f for f in flat.MAIN}; _m4=raw(flat.B+'body.nif')
for m in sorted(FLAT): put(m,flat.flat(m,FILES[m][0] if m in FILES else raw(m),_m4),m)
put(flat.HANDLE,flat.carry(raw(flat.B+'bodym16.nif'),raw(flat.B+'foregrips/foregrip.nif')),flat.B+'bodym16.nif')
# its own optics hang on the same rail. Their folded front sight sits where a carbine's handguard ends, so it goes
M16NEW={}
for k in sorted(k for k in O if k[0]=='wzxm4.esp' and O[k]['apn']=='ap_M16_WZXM4_Scope' and O[k]['model'] and not O[k]['full'].endswith('Ironsights')):
    m=mp(O[k]['model']); front={s[0] for s in mo(m)[0] if len(s[1]) and s[1][:,1].min()>20}; n=Nif(raw(m)); h=n.hide(lambda s: s in front); assert h,m
    M16NEW[m]='meshes/ironman/shared/wzxm4/m16_'+m.split('/')[-1]; put(M16NEW[m],n,m)
# shared parts
NEW={}
def share(m,child,hide=None,key=None):
    n=Nif(raw(m)); n.set_child(child); h=n.hide(hide) if hide else []
    new='meshes/ironman/shared/'+key.replace(' ','_').replace('.esp','')+'/'+m.split('/')[-1]; put(new,n,m); NEW[m,child]=new; return h
FOLD=lambda s: bool(re.match(r'IronSight|FrontSight|RearSight',s))
for k,m,rx in S:
    h=share(m,'C-IM_Rail_'+SPACE[k[0]][0],FOLD,k[0]); print(O[k]['full'],'hidden',h) if (len(h)!=2 and k[0] in('mk18.esp','aac_honeybadger.esp')) else 0
for k,m,rx,sp,sup in Mz: share(m,'C-IM_Thread_'+sp,None,k[0])
# the Warden's own muzzle device stands out further, so on other barrels it would hang in the air
for k,m,rx,sp,sup in Mz:
    if 'Warden' in O[k]['full']:
        f=NEW[m,'C-IM_Thread_'+sp]; n=Nif(FILES[f][0]); [n.move(i,(0,-.3,0)) for i in n.kids(0) if i>=0 and ('Shape' in n.blk[i][0] or n.blk[i][0].endswith('Node'))]; put(f,n,m)
# magazines of the MSBS moved to where the ACR's and the Mk 18's sit
BOX=Nif(raw(GD[1][1]))
MAGS=[(k,m) for k,m in GD]
for k,m in GD:
    if 'msbs' in k[0] and 'Surefire 60' not in O[k]['full']:       # both guns have that one
        n=Nif(raw(m)); wm=[i for i,b in enumerate(n.blk) if b[0]=='NiNode' and n.name(i)=='WeaponMagazine'][0]; c=0
        for i in n.kids(wm):
            if i>=0 and not n.name(i).startswith('WeaponMagazineChild'): n.move(i,(-.02,20.65,-.7)); c+=1
        # the collision box would stay behind, so take the one of an ACR magazine, which sits in the new place
        a,b=n.find('bhkNPCollisionObject')[0],n.find('bhkPhysicsSystem')[0]; x,y=BOX.find('bhkNPCollisionObject')[0],BOX.find('bhkPhysicsSystem')[0]
        assert n.blk[a][1][:4]==BOX.blk[x][1][:4]==b'\0'*4,'collision not on the first node'; assert n.blk[a][1][6:10]==struct.pack('<i',b),n.blk[a][1].hex()
        n.blk[a][1]=n.blk[a][1][:10]+BOX.blk[x][1][10:]; n.blk[b][1]=BOX.blk[y][1]
        assert c>=1,(m,c); new='meshes/ironman/shared/msbs/'+m.split('/')[-1]; put(new,n,m); NEW[m,'mag']=new
def write():
    shutil.rmtree(OUT,ignore_errors=True)
    with zipfile.ZipFile('/tmp/newmodels.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p,(d,_) in FILES.items():
            os.makedirs(os.path.dirname(OUT+p),exist_ok=True); open(OUT+p,'wb').write(d); assert Nif(d).out()==d
            z.writestr(p+'.pickle',pickle.dumps(cm.shrink(d)))
def newmodels():
    """models with the changed files in front"""
    return aim.assemble.Models(*mo.paths,'/tmp/newmodels.zip')
if __name__=='__main__':
    write(); print(len(edits),'gun models',len(FILES)-len(edits),'part models',sum(len(d) for d,_ in FILES.values())/1e6,'MB')
    for k,v in sorted(SLOTMODELS.items()): print(k,len(v))
