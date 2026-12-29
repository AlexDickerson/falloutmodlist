"""Shared sights, muzzle devices, lights and lasers for the pistols: the models."""
from ps8 import *
import meshes,furnplug as fp
from meshes import FILES,put
from furnbuild import wrap,quat,DON as _D
from magswap import join,inv
FILES.clear(); meshes.OUT='/tmp/modp/'
EYE=np.eye(3)
SAME={'RMR':'RMR','SRO$':'SRO','FastFire':'(?i)fastfire','EFLX':'EFLX','Deltapoint':'(?i)delta ?point','Docter':'Docter','Romeo 1 PRO':'Romeo 1','Romeo 2$':'Romeo 2$','Romeo 2 Shroud':'Shroud','Romeo Zero':'Zero','Romeo M17':'M17','ACRO':'ACRO','LP945':'LP945','G.I. Mini':'G\\.I\\.|"Mini"','Solozero':'Solozero','407C':'407C'}
# surface the sight stands on, on its own gun, and its middle across
STAND={'k':(0,4.91),'p':(-.04,4.98),'e':(-.07,4.47),'m':(0,4.80),'h':(-.02,5.28)}
# muzzle devices: gun, name, does it fit .45, is it a suppressor, regex of the same thing
MUZ=[('k','Ti-Rant',1,1,'Ti-?Rant'),('k','Ospray',1,1,'Osp[re]'),('e','Obsidian',1,1,'Obsidian'),('h','Socom',1,1,'(?i)socom'),('e','Oil Filter$',1,1,'(?i)oil ?filter|Filter Supp|Makeshift Supp'),
('g','Gemtech',0,1,'Suppressor Gemtech$'),('p','Lunar$',0,1,'Lunar$'),('p','Lunar Short',0,1,'Lunar Short'),('p','Aurora II$',0,1,'Aurora'),('p','Tundra',0,1,'Tundra'),('p','Illusion9',0,1,'Illusion'),('p','Ryder9',0,1,'Ryder'),('m','Monolithic',0,1,'Monolithic'),
('k','SLR Synergy',1,0,'Synergy'),('m','Muzzle Break',0,0,'Muzzle Break$'),('c1','Heavy Compensator',1,0,'Heavy Compensator')]
BORE={'k':(0,3.98),'e':(0,3.52),'h':(-.08,4.31),'g':(.01,3.94),'p':(-.03,4.34),'m':(0,3.95),'c1':(0,3.26)}
LIT=[('k','APL$',0,'APL"?$'),('k','APLc',0,'APLc'),('k','TLR-1',0,'TLR-?1'),('k','TLR-7',0,'TLR-?7'),('k','X300',0,'X300'),('p','Foxtrot 2',0,'Foxtrot 2'),('p','DBAL',1,'DBAL'),('p','Viridian',1,'Viridian'),('p','X400',1,'X400'),('m','Tac Laser',1,'Tac Laser'),('m','5mW',1,'5mW')]
# hosts. sight: own part, point (or slide models), bone, rear edge y, surface z, x. muzzle: own suppressor, own brake, bore, y. light: own light, own laser
H={'k':dict(cal=45,s=('RMR','p-rearsight',None,-.92,4.91,0),m=('Ti-Rant','Synergy'),l=('TLR-7',None)),
'e':dict(cal=45,s=('Mini','p-scope','WeaponBolt',-1.18,4.47,0),m=('Obsidian',None),l=('Inforce','"?Laser Sight$')),
'g':dict(cal=9,s=('Deltapoint','p-glock19xsights',None,-1.2,4.70,0),m=('Gemtech','Compensator'),l=('APLc','Viridian')),
'p':dict(cal=9,s=('SRO$','p-scoperear',None,-.69,4.98,-.04),m=('Lunar$','PMM'),l=('TLR7','Viridian')),
'm':dict(cal=9,s=('LP945','p-scope',None,-1.1,4.80,0),m=('Monolithic','Break'),l=('5mW','5mW')),
'h':dict(cal=45,s=('407C','p-scope',None,-2.0,5.28,-.02),m=('Socom','Heavy Comp'),l=None),
'a':dict(cal=45,s=('Circle','p-scope','WeaponBolt',.55,4.74,-.02),m=('Suppressor','Muzzle Brake'),l=None),
'c1':dict(cal=45,s=('DeltaPoint','p-scope',None,-.66,3.99,.02),m=('Covert','Heavy Compensator'),l=None),
's1':dict(cal=45,s=('45 Auto Heavy Sight','p-colt7520rearsight',None,-1.35,4.72,.01),m=('45 Auto Suppressor','Russell'),l=None),
'c9':dict(cal=9,s=('Micro T1','p-scope',None,.75,4.64,0),m=('Lightweight','- Compensator'),l=('- Flashlight','Combination')),
's9':dict(cal=9,s=('Red Dot','p-colt7520rearsight',None,-1.35,5.09,.01),m=('N99 Suppressor','Moth'),l=None),
'r':dict(cal=9,s=('Micro Reflex','p-scope',None,-.45,4.92,.01),m=(r'(?<!shift )Suppressor$','(?<!shift )Compensator$'),l=('Flashlight','Laser')),
'w':dict(cal=45,s=('Micro Reflex','p-scope',None,.45,4.37,0),m=(r'(?<!avy )Suppressor$','(?<!avy )Compensator$'),l=('Flashlight','Laser$')),
'n':dict(cal=9,s=('Dot','p-scope','WeaponBolt',None,None,0),m=('Suppressor','Muzzle Brake'),l=None),
'b':dict(cal=9,s=('Micro Reflex','p-dakbhprearsight','WeaponBolt',.1,4.69,-.02),m=(r'(?<!shift )Suppressor$','Muzzle Brake'),l=None),
'sb':dict(cal=9,s=('HP Heavy','p-colt7520rearsight',None,-1.35,4.72,.01),m=('N99 Suppressor','Hi Power Muzzle Brake'),l=None),
'd':dict(cal=9,s=(r'(?<!cal )Reflex','p-scope',None,-.82,4.55,0),m=(r'(?<!shift )Suppressor$','Compensator'),l=None),
't':dict(cal=9,s=('Micro T1','p-scope',None,-.5,4.58,0),m=('Lightweight','- Compensator'),l=('- Flashlight','5mW'))}
def own(h,kind):
    w=WN[h]; d=H[h]
    rx={'Sight':d['s'][0],'Supp':d['m'][0],'Brake':d['m'][1],'Light':d['l'] and d['l'][0],'Laser':d['l'] and d['l'][1]}[kind]
    return find(w,rx,'Muzzle' if kind in('Supp','Brake') else 'Scope|Sight' if kind=='Sight' else '') if rx else []
def where(w,k):
    """box of a part on its gun; a barrel or frame that offers its slot is put in first"""
    r=[x for x in dflt(w)]; ex=[]; drop=[O[k]['ap']]
    if not any(O[k]['ap'] in O[x]['slots'] for x in r):
        z=[x for x in sorted(FIT[w]) if x in C and O[k]['ap'] in O[x]['slots'] and O[x]['model']]
        if z: ex=[z[0]]; drop.append(O[z[0]]['ap'])
    b=build(w,[(x,mp(O[x]['model'])) for x in ex]+[('X',mp(O[k]['model']))],drop); q=bb(b); 
    if 'X' in b[2]+b[3] or q is None: v=np.concatenate([s[1] for s in mo(mp(O[k]['model']))[0] if len(s[2]) and not s[3]]); return v.min(0),v.max(0),b,ex
    return q[0],q[1],b,ex
DON={}
def move(kind,h,k,o,hide=()):
    m=mp(O[k]['model']); n=Nif(open(RAW+m,'rb').read())
    if hide: got=n.hide(lambda s:s in hide); assert got,(m,hide)
    # the part's own place on its gun: its model is drawn where its own connect point puts it
    lo,hi,b,ex=where(WN[h],k); v=np.concatenate([s[1] for s in mo(m)[0] if len(s[2]) and not s[3]]); full=np.concatenate([s.points for s in b[0] if s.part=='X' and not s.effect and len(s.faces)] or [v]); sh=full.min(0)-v.min(0); assert abs(full.max(0)-v.max(0)-sh).max()<.02,(m,sh)
    wrap(n,[-float(a) for a in np.array(o)-sh]); n.set_child('C-IM_'+kind); new='meshes/ironman/shared/pistol/%s/%s'%(WN[h][0].split('.')[0],m.split('/')[-1]); assert new not in FILES,new; put(new,n,m); return new
def parts():
    for h,rx,a in SIGHT:
        k=find(WN[h],rx,a)[0]; lo,hi,b,_=where(WN[h],k); front=[s.name for s in b[0] if s.part=='X' and not s.effect and s.points[:,1].min()>8]
        DON.setdefault('Sight',[]).append((h,k,move('Sight',h,k,(STAND[h][0],lo[1],STAND[h][1]),front),SAME[rx],45))
    for h,rx,c45,sup,same in MUZ:
        k=find(WN[h],rx,'Muzzle')[0]; lo,hi,_,_=where(WN[h],k); DON.setdefault('Supp' if sup else 'Brake',[]).append((h,k,move('Muzzle',h,k,(BORE[h][0],lo[1],BORE[h][1])),same,45 if c45 else 9))
    for h,rx,las,same in LIT:
        k=find(WN[h],rx,'(?i)rail|laser')[0]; lo,hi,_,_=where(WN[h],k); DON.setdefault('Laser' if las else 'Light',[]).append((h,k,move('Under',h,k,((lo[0]+hi[0])/2,lo[1],hi[2])),same,45))
def carriers(w,pt):
    out=defaultdict(list)
    for k in FIT[w]:
        if O[k]['model']:
            y=mo(mp(O[k]['model']))
            if y and any(p[1].lower()==pt for p in y[1]): out[mp(O[k]['model'])].append(k)
    return out
PT={}  # model -> [(point name, bone, place in the model's own space)]
MISS=[]
def world(m,pt):
    y=mo(m); p=next(p for p in y[1] if p[1].lower()==pt); return y,join(y[3].get(p[0],(EYE,np.zeros(3),1.)),p[2]),p[0]
def hostpoint(h,kind,pt,bone,to,builds):
    """builds: (parts first in) for the reference; the shift from the gun's own point to `to` is kept on every model that has the point"""
    w=WN[h]; b=builds; at=b[1].get(pt); assert at is not None,(h,pt,sorted(b[1])); rel=np.array(to,float)-at[1]
    for m in carriers(w,pt):
        if not os.path.exists(RAW+m): MISS.append((h,m)); continue
        y,wp,bn=world(m,pt); bo=bone if bone and bone in y[3] else bn
        # model space = gun space for these bodies unless the part itself hangs on a moved point
        turn=at[0]@wp[0].T; loc=wp[1]+turn.T@rel; j=join(inv(y[3].get(bo,(EYE,np.zeros(3),1.))),(turn.T,loc,1.)); PT.setdefault(m,[]).append((kind,bo,j,h))
def hosts():
    global SURF
    for h,d in H.items():
        w=WN[h]; k=own(h,'Sight')[0]; b=build(w,(),[O[k]['ap']]); s=d['s']; y,z=s[3],s[4]
        if h=='n':
            P,F=merged(b[0]); prof=[(q,top(P,F,q+.01,(.01,))[0]) for q in np.arange(-3,6,.25)]; y,z=N9
        hostpoint(h,'Sight',s[1],s[2],(s[5],y,z),b)
        k=own(h,'Supp')[0]; lo,hi,b2,ex=where(w,k); q=mo(mp(O[k]['model'])); c=[p for p in q[2]] if q else []
        pt='p-muzzle'; x0,z0=XZ.get(h) or ((lo[0]+hi[0])/2,(lo[2]+hi[2])/2); hostpoint(h,'Muzzle',pt,None,(x0,lo[1],z0),b2)
        if d['l']:
            k=own(h,'Light')[0]; lo,hi,b3,ex=where(w,k); q=[p[1] for p in b3[0] if 0]; hostpoint(h,'Under',UPT[h],None,((lo[0]+hi[0])/2,lo[1],hi[2]),b3)
    for m,l in PT.items():
        n=Nif(open(RAW+m,'rb').read()); new=[]; have=n.parents()
        for kind,bo,j,h in l:
            if any(x[1]=='P-IM_'+kind for x in new): 
                o=next(x for x in new if x[1]=='P-IM_'+kind); assert abs(np.array(o[3])-j[1]).max()<.15,(m,kind,h,o[3],j[1]); continue
            new.append((bo,'P-IM_'+kind,quat(j[0]),tuple(float(a) for a in j[1]),float(1/1.)))
        assert not any(x[1].startswith('P-IM_') for x in have); n.add_parents(new); put(m,n,m)
N9=(0.,4.57)
XZ={'k':(0,3.98),'e':(0,3.52),'p':(-.03,4.34),'g':(.01,3.94),'h':(-.08,4.31),'r':(0,4.06)}
UPT={'k':'p-lowerrail','e':'p-1911lowerrail','g':'p-glockxlasersight','p':'p-lowerrail','m':'p-glockxlasersight','c9':'p-underbarrelnv','r':'p-dakaccessory','w':'p-dakaccessory','t':'p-underbarrelnv'}
def write(out='/tmp/modp/',z='/tmp/newp.zip'):
    import shutil,zipfile,pickle,cm; shutil.rmtree(out,ignore_errors=True)
    with zipfile.ZipFile(z,'w',zipfile.ZIP_STORED) as f:
        for p,(d,_) in FILES.items(): os.makedirs(os.path.dirname(out+p),exist_ok=True); open(out+p,'wb').write(d); assert Nif(d).out()==d; f.writestr(p+'.pickle',pickle.dumps(cm.shrink(d)))
def models_():
    parts(); hosts(); write(); return aim.assemble.Models(*mo.paths,'/tmp/newp.zip')
if __name__=='__main__':
    nm=models_(); print('files',len(FILES),'hosts',len(PT),'missing raw',MISS); print({k:len(v) for k,v in DON.items()})
    for h in H:
        print(h,W[WN[h]]['full'],{k:[(O[x]['full'],O[x]['apn']) for x in own(h,k)] for k in('Sight','Supp','Brake','Light','Laser')})
    pickle.dump((DON,PT),open('/tmp/pist.pkl','wb'))
