"""Shared parts for the AK pattern guns: the models. Every part is moved by one shift per gun, because the receivers share one layout."""
import ps8,re
from ps8 import *
import ak4,meshes,furnplug as fp
from meshes import FILES,put
from furnbuild import wrap,quat
from magswap import join,inv
from nifmove import places,grow,bring
FILES.clear(); meshes.OUT='/tmp/moda/'
EYE=np.eye(3); G=ak4.G
AK=dict(zip(('M','MA','M7','Z1','Z2','Z7','T','C','B'),G))
# receiver: middle, rear face, underside just in front of it, top of the cover
REC={'M':(.34,-3.75,.51,6.30),'Z1':(0,-3.6,.43,6.05),'Z7':(0,-3.6,.43,6.05),'Z2':(-.02,-3.6,.67,7.1),'T':(.25,-5.0,.15,6.25),'C':(.27,-4.35,.42,6.33),'B':(.33,-4.2,.30,6.06)}
MWS,ZS='M','Z7'
# (gun, part, slot, regex of the same thing on another gun, title)
P_={'Stock':[('Z1','Magpul CTR$','CTR|Magpul','Magpul CTR'),('Z7','PT-1','PT-1','ZenitCo PT-1'),('Z7','PT-3','PT-3','ZenitCo PT-3'),('Z7','Fab Defense','(?i)fab','FAB Defense UAS'),('Z7','MRVI$','MRVI','MRVI'),('Z7','Armacon','Armacon','Armacon'),('Z7','AKMS','AKMS','AKMS Stock'),('Z7','AK-12$','AK-12$','AK-12 Stock'),('Z7',r'AK-12 \(New','AK-12 \\(New','AK-12 Stock (New)'),
 ('M','FORGE TAC Ultralight','Ultralight','FORGE TAC Ultralight'),('M','FSS Close','FSS Close','FSS Close Quarters Stock'),('M','Skeleton','Skelet|Triang','Skeleton Stock'),('M','Tactical Stock','Tactical Stock','Tactical Stock'),('M','Commando','Commando','Commando Stock'),('M','Field LMG','Field LMG','Field LMG Stock')],
'PGrip':[('Z1','RK-3','RK-3','ZenitCo RK-3'),('Z1','MOE','MOE','Magpul MOE Grip'),('Z1','FAB$','FAB$','FAB Defense Grip'),('Z1','CAA','CAA','CAA G47 Grip'),('Z1','AK-12$','AK-12$','AK-12 Grip'),('M','Demo-X2','Demo-X2','Demo-X2 Grip'),('M','FORGE TAC','FORGE','FORGE TAC Combat Grip'),('M','True-Tac','True-Tac','True-Tac Grip'),('M','Ivanov','Ivanov','Ivanov ST-70 Grip')],
'Supp':[('Z1','Hexagon 7.62$','Hexagon 7.62$','DTKP Hexagon 7.62'),('Z1','Hexagon Short','Hexagon Short 7','DTKP Hexagon Short 7.62'),('Z1','PBS-1','PBS-1','PBS-1 Suppressor'),('M','Monolithic','Monolithic','Monolithic Suppressor'),('M','HMRES','HMRES','HMRES Mod Suppressor'),('M','Colossus','Colossus','Colossus Suppressor'),('M','VT-7','VT-7','VT-7 Spiritfire Suppressor')],
'Brake':[('Z1','KeyMo','KeyMo','KeyMo Muzzle Brake'),('Z1','Pyro','Pyro','Dead Air Pyro'),('Z1','DTK-1L','DTK-1L','ZenitCo DTK-1L'),('M','Casus','Casus','Casus Brake'),('M','Zenith-10','Zenith','Zenith-10 Compensator'),('M','Purifier','Purifier','Purifier Muzzle Brake'),('M','L4R','L4R','L4R Flash Hider')],
'Side':[('Z1','PK-AS .Dovetail','PK-AS','Belomo PK-AS'),('Z1','OKP-7','OKP-7','OKP-7'),('Z1','PSO-1','PSO','BelOMO PSO-1'),('Z1',r'Jupiter \(B','Jupiter','Valday 1P87, Side Rail'),('Z1',r'EXPS3 \(B','XPS3|EOTech','EOTech EXPS3, Side Rail'),('Z1','Kobra.*B-13','Kobra','EKP-8-18 Kobra, Side Rail'),('Z1','Monstrum.*B-13','Monstrum','Monstrum Prism, Side Rail'),('Z1','PO156.*B-13','PO156','NPZ PO156, Side Rail'),('Z1','OKP-3.*B-13','OKP-3','OKP-3, Side Rail'),('Z1','P1x42.*B-13','P1x42','Pilad P1x42, Side Rail'),('Z1','Brevis.*B-13','Brevis','Pilad Brevis 2.5x, Side Rail'),('Z1','PS-320.*B-13','PS-320','Valday PS-320, Side Rail'),('Z1','UH-1.*B-13','UH-1','Razor AMG UH-1, Side Rail')],
'Top':[('M','Slate','Slate','Slate Reflector'),('M','Recharge','Recharge','SZ Recharge-DX'),('M','Microflex','Microflex','Microflex LED'),('M','LP945','LP945','Cronen LP945 Mini Reflex'),('M','Solozero','Solozero','Solozero Mini Reflex'),('M','Corio','Corio','Corio RE-X Pro'),('M','OP-V4','OP-V4','AIM OP-V4'),('M','Monocle','Monocle','Monocle Reflex Sight'),('M','Battle Optic','Battle Optic','SZ Battle Optic'),('M','Hawksmoor','Hawksmoor','Hawksmoor')],
'Vert':[('Z7','RK-0','RK-0','ZenitCo RK-0'),('Z7','RK-1','RK-1','ZenitCo RK-1'),('Z7','RK-2','RK-2','ZenitCo RK-2'),('Z7','RK-4','RK-4','ZenitCo RK-4'),('Z7','RK-6','RK-6','ZenitCo RK-6'),('Z7','RVG','RVG','Magpul RVG'),('Z7','SHIFT Grip','SHIFT Grip','Fortis SHIFT Grip'),('Z7','SHIFT Short','SHIFT Short','Fortis SHIFT Short Grip'),
 ('M','Merc F','Merc F','Merc Foregrip'),('M','Operator','Operator','Operator Foregrip'),('M','Ranger','Ranger','Ranger Foregrip'),('M','Bruen Heavy','Bruen Heavy','Bruen Heavy Support Grip'),('M','Bruen Tactical','Bruen Tac','Bruen Tactical Vertical Grip'),('M','Bruen Pivot','Bruen Pivot','Bruen Pivot Vertical Grip'),('M','Holger','Holger','Holger Vertical Grip'),('M','Skeletal','Skeletal','SL Skeletal Vertical Grip')],
'Laser':[('Z7','Perst-3','Perst-3','ZenitCo Perst-3'),('Z7','Perst-4','Perst-4','ZenitCo Perst-4'),('Z7','NGAL','NGAL','EOTech NGAL'),('Z7','Klesh','Klesh','ZenitCo 2P Klesh'),('B','5mW','5mW','5mW Laser'),('B','Tac Laser','Tac Laser','Tac Laser')]}
SLOT={'Stock':{'M':'Akilo47_Grip','Z':'Zenit_Stock','T':'gun_Grip','C':'AKnvStocks','B':'MWPP19_Grip'},'PGrip':{'M':'ModPistolGrip','Z':'Zenit_PistolGrip','C':'gun_Grip'},'Muz':{'M':'Muzzle','Z':'Muzzle','T':'Muzzle','C':'Muzzle','B':'Muzzle'},'Sight':{x:'_Scope$' for x in 'MZTCB'},'Vert':{'M':'ModRailLower$','Z':'Zenit_RailLower$'},'Laser':{'Z':'RailRight$','C':'RailLowerGrip','B':'ModRailUpper'}}
grp=lambda kind: {'Supp':'Muz','Brake':'Muz','Side':'Sight','Top':'Sight'}.get(kind,kind)
CH={'Stock':'Stock','PGrip':'PGrip','Supp':'Muzzle','Brake':'Muzzle','Side':'SideRail','Top':'TopCover','Vert':'Lower','Laser':'Side'}
# the gun's own part that lends its slot, keywords and hand position
OWN={'Stock':{'M':r'\] Standard','Z1':'Magpul CTR$','Z2':'Magpul CTR$','Z7':'Magpul CTR$','T':'Polymer','C':'Modern','B':'FSS'},'PGrip':{'M':'Demo-X2','Z1':'MOE','C':'Ergonomic'},'Supp':{'M':'Tactical Supp','Z1':'PBS-1','Z7':'PBS-4','T':'Army Supp','C':'Tactical Supp','B':'Tactical Supp'},
'Brake':{'M':'Casus','Z1':'DTK-1L','Z7':'DTK-1$','T':'Army Muzzle','C':'Heavy Muzzle','B':'Muzzle Brake'},'Side':{'M':'Slate','T':'Holomoon','C':'SRS02'},'Top':{'T':'Holomoon','C':'SRS02'},'Vert':{'M':'Merc F','Z7':'RK-1'},'Laser':{'Z7':'Perst-4','C':'1mW','B':'5mW'}}
def part(g,kind,rx):
    return find(AK[g],rx,SLOT[grp(kind)][g[0]])[0]
def dfl(w,k):
    """default parts, with whatever offers the slot of part k first in"""
    d=[x for x in dflt(w) if O[x]['ap']!=O[k]['ap']]; ap=O[k]['ap']
    if not any(ap in O[x]['slots'] for x in d):
        z=[x for x in sorted(FIT[w]) if x in C and ap in O[x]['slots'] and O[x]['model']]; q=[x for x in z if re.search('B-10M',O[x]['full'])] or z
        if q: d=[x for x in d if O[x]['ap']!=O[q[0]]['ap']]+[q[0]]
    return d
def bld(w,k,extra=(),models=None): return aim.assemble.build(models or mo,base(w),[(x,mp(O[x]['model'])) for x in dfl(w,k) if O[x]['model']]+list(extra))
def solid(b,part='X'):
    q=[s.points for s in b[0] if s.part==part and not s.effect and len(s.faces)]; return np.concatenate(q)
def where(w,k):
    b=bld(w,k,[('X',mp(O[k]['model']))]); assert 'X' not in b[2]+b[3],(w,O[k]['full']); v=solid(b); return v.min(0),v.max(0),b
def bore(v):
    """middle of a muzzle device where it meets the barrel"""
    y=v[:,1].min(); q=v[v[:,1]<y+1.2]; return (q[:,0].min()+q[:,0].max())/2,y,(q[:,2].min()+q[:,2].max())/2
LOW={'M':(.36,22.5,1.60),'Z7':(0.,21.8,1.70)}; LAS={'Z7':(1.5,23.3,3.2),'B':(2.05,25.9,3.15)}; GRIP={'M':(.34,1.6,.70),'Z1':(0,1.6,.60)}
BAR={}
def anchor(g,kind,k=None):
    r=REC[g]
    if kind=='Stock': return r[:3]
    if kind=='Side': return r[0],r[1],r[2]+(.4 if g=='T' else 0)   # clears the ridge on the Type 56's cover
    if kind=='Top': return r[0],r[1],r[3]
    if kind=='PGrip':
        if g in GRIP: return GRIP[g]
        lo,hi,_=where(AK[g],part(g,kind,'Standard')); return (lo[0]+hi[0])/2,float(hi[1]),float(hi[2])
    if kind in('Supp','Brake'):
        x,y,z=BAR[g]=BAR.get(g) or bore(solid(where(AK[g],part(g,'Supp',OWN['Supp'][g]))[2])); return x,y,z
    if kind=='Vert': return LOW[g]
    if g in LAS: return LAS[g]
    lo,hi,_=where(AK[g],k or part(g,kind,OWN[kind][g])); return float(lo[0]),float((lo[1]+hi[1])/2),float((lo[2]+hi[2])/2)
DON={}
def parts():
    for kind,l in P_.items():
        for g,rx,same,title in l:
            k=part(g,kind,rx); m=mp(O[k]['model']); n=Nif(open(RAW+m,'rb').read()); lo,hi,b=where(AK[g],k); v=np.concatenate([s[1] for s in mo(m)[0] if len(s[2]) and not s[3]]); full=solid(b); sh=full.min(0)-v.min(0); assert abs(full.max(0)-v.max(0)-sh).max()<.02,(m,sh)
            o=anchor(g,kind)
            if kind in('Supp','Brake'): o=(o[0],float(lo[1]),o[2])
            if kind=='PGrip': o=(o[0],o[1],o[2])
            wrap(n,[-float(a) for a in np.array(o)-sh]); n.set_child('C-IM_'+CH[kind]); new='meshes/ironman/shared/ak/%s/%s_%s'%(AK[g][0].split('.')[0],kind.lower(),m.split('/')[-1])
            if new in FILES: new=new.replace('.nif','_%x.nif'%k[1]); assert new not in FILES
            put(new,n,m); DON.setdefault(kind,[]).append((g,k,new,same,title))
HOSTS={k:list(v) for k,v in OWN.items()}
# magazines: another gun's body on this gun's own magazine, so its own reload moves it. host part, body; donors
MAGH={'M':(13,r'Mag_SEModel'),'Z1':(377,r'MAG_762'),'T':(94,r'Cube'),'C':(3997,r'MAG_762')}
MAGD=[('Z1',379,'Magpul PMAG AK','TC'[:1]+'M'),('Z1',378,'US Palm AK30','MTC'),('T',91,'Bakelite 30rnd Magazine','MC'),('M',466,'Polymer 20rnd Magazine',('Z1',)),('M',469,'45rnd Magazine',('Z1','T'))]
def mags():
    import magswap
    magswap.SKIP=re.compile('(?i)bullet|casing|primer|762x39|HAndmad|ammo|follower|InPrt'); out=[]
    for dg,di,title,hs in MAGD:
        for h in hs:
            hk,rx=MAGH[h]; hk=(AK[h][0],hk); dk=(AK[dg][0],di); magswap.BODY=re.compile(rx); a,info=magswap.swap(mp(O[hk]['model']),mp(O[dk]['model']))
            new='meshes/ironman/shared/ak/mags/%s_%s'%(AK[h][0].split('.')[0],re.sub(r'\W+','',title).lower()+'.nif'); put(new,a,mp(O[hk]['model'])); out.append((h,hk,dk,new,title)); print('mag',h,title,info)
    return out
PT={}; MISS=[]
def carriers(ws,pt):
    out=defaultdict(list)
    for w in ws:
        for k in FIT[w]:
            if O[k]['model']:
                y=mo(mp(O[k]['model']))
                if y and any(p[1].lower()==pt for p in y[1]): out[mp(O[k]['model'])].append(k)
    return out
FAM={'M':('M','MA','M7'),'Z1':('Z1','Z2','Z7'),'Z7':('Z7','Z2')}
def t56():
    """the Type 56's stock parts hold its pistol grip, so a shared stock there gets the gun's bare grip (its Stockless part) with it"""
    own=part('T','Stock',OWN['Stock']['T']); gk=part('T','Stock','Stockless'); m=mp(O[gk]['model']); to=np.array(anchor('T','Stock'),float)
    b=bld(AK['T'],own,[('X',mp(O[gk]['model']))]); raw_=np.concatenate([s[1] for s in mo(m)[0] if len(s[2]) and not s[3]]); gun=solid(b); move_=gun.min(0)-raw_.min(0)
    assert abs((gun.max(0)-raw_.max(0))-move_).max()<.01,'grip is turned'
    out={}
    for dg,k,new,same,title in DON['Stock']:
        if dg[0]=='T': continue
        a=Nif(FILES[new][0]); g=Nif(open(RAW+m,'rb').read()); w,pl=places(g); sh=[i for i in pl if 'TriShape' in g.blk[i][0]]
        grow(a,0,[bring(a,g,i,join((EYE,move_-to,1.),w[i])) for i in sh]); f=new.replace('/shared/ak/','/shared/ak/t56/'); assert f not in FILES; put(f,a,m); out[new]=f
    print('t56 grip moved',np.round(move_,2).tolist(),'to',to.tolist(),len(out)); return out
def hostpoint(g,kind):
    own=part(g,kind,OWN[kind][g]); w=AK[g]; b=bld(w,own); y=mo(mp(O[own]['model'])); pt=PTN.get((g,kind)) or 'p-'+y[2][0][2:].lower(); at=b[1].get(pt); assert at is not None,(g,kind,pt,sorted(b[1]))
    to=np.array(anchor(g,kind,own),float); fam=(g,) if kind=='Stock' and g!='M' or kind=='Supp' and g=='Z1' else FAM.get(g,(g,))
    for m in carriers([AK[f] for f in fam],pt):
        if not os.path.exists(RAW+m): MISS.append((g,m)); continue
        q=mo(m); p=next(p for p in q[1] if p[1].lower()==pt); bo=q[3].get(p[0],(EYE,np.zeros(3),1.)); own_=join(bo,p[2])
        rel=join(inv(at),(EYE,to,1.)); new=join(p[2],rel); PT.setdefault(m,[]).append((CH[kind],p[0],new,g))
PTN={('M','Laser'):'p-modrailupper',('B','Laser'):'p-modrailupper'}
def hosts():
    for kind,gs in HOSTS.items():
        if kind=='Brake': continue
        for g in gs: hostpoint(g,kind)
    for m,l in PT.items():
        n=Nif(open(RAW+m,'rb').read()); new=[]
        for ch,bo,j,g in l:
            o=next((x for x in new if x[1]=='P-IM_'+ch),None)
            if o: assert abs(np.array(o[3])-j[1]).max()<.2,(m,ch,g,o[3],j[1]); continue
            new.append((bo,'P-IM_'+ch,quat(j[0]),tuple(float(a) for a in j[1]),1.))
        n.add_parents(new); put(m,n,m)
def write(out='/tmp/moda/',z='/tmp/newa.zip'):
    import shutil,zipfile,pickle,cm; shutil.rmtree(out,ignore_errors=True)
    with zipfile.ZipFile(z,'w',zipfile.ZIP_STORED) as f:
        for p,(d,_) in FILES.items(): os.makedirs(os.path.dirname(out+p),exist_ok=True); open(out+p,'wb').write(d); assert Nif(d).out()==d; f.writestr(p+'.pickle',pickle.dumps(cm.shrink(d)))
if __name__=='__main__':
    import pickle
    parts(); DON['T56']=t56(); hosts(); DON['Mag']=mags(); write(); print('files',len(FILES),'guns',len(PT),'missing',MISS); print({k:len(v) for k,v in DON.items()},{k:np.round(v,2).tolist() for k,v in BAR.items()})
    for kind in OWN:
        for g in OWN[kind]: print(kind,g,O[part(g,kind,OWN[kind][g])]['full'],np.round(anchor(g,kind),2).tolist())
    pickle.dump((DON,PT),open('/tmp/aks.pkl','wb'))
