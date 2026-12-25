"""What is shared with what, and where each part's own space sits. All lengths in game units (1.43 cm)."""
from eye import *
from nat import optic
# donors' own spaces: (scale, rail (x, y, z)) for sights; y = middle of the mod's small optics
SPACE={'mk18.esp':('K',1.,(.26,8.0,6.70)),'aac_honeybadger.esp':('H',1.,(.27,8.5,6.78)),'escape from boston - kac sr-25.esp':('E',1.,(0,4.0,6.02)),
'mwiistango25.esp':('W',1.,(.37,4.8,6.27)),'escape from boston - msbs grot b.esp':('M',1.235,(.27,7.3,7.59))}
MSPACE={'A':(.27,30.53,4.42),'K':(.26,30.76,4.41),'B':(.27,19.4,4.65),'S':(.31,49.45,3.77)}
SIGHTS={'escape from boston - kac sr-25.esp':{'Holosun AEMS':'AEMS','EXPS3-0 - B':r'EXPS','XPS3-2 - B':r'(?<!E)XPS|UltraShot','Romeo 8T':'8T','UH-1':'UH-1','HAMR':'HAMR','BRAVO4':'(?i)bravo4'},
'mk18.esp':{'ACOG':'ACOG|TA02','SpecterDR':'Spect(er|re)DR','CQBSS':'CQBSS','CompM4S':'(?i)CompM4|Comp M2','T-1 M2':'T-1|T-2','C-More':'C-More','Delta Point':'Delta ?Point','EOTech 552':'EOTech( 552)?$','Romeo 3XL':'Romeo.*XL'},
'aac_honeybadger.esp':{'"MRO" w/ Riser':'MRO','ACRO':'ACRO','"SRO" w/ Riser':'SRO','OKP-7':'OKP-7'},
'mwiistango25.esp':{'HoloTherm':'HoloTherm','Thermo-Optic X9':'Thermo-Optic','Kazan-Holo':'Kazan'},
'escape from boston - msbs grot b.esp':{'Kobra':'Kobra','SRS-02':'SRS.?02','HE510C':'510C'}}
owner={}
for (t,m),v in P.items():
    for w,k in v: owner.setdefault(k,w)
S=[]   # (part, model, tag)
for p,d in SIGHTS.items():
    for n,rx in d.items():
        c=[(k,m) for k,m in SD if k[0]==p and n in O[k]['full'] and not O[k]['apn'].endswith('ScopeI')]
        c=[x for x in c if not(n.startswith('XPS') and 'EXPS' in O[x[0]]['full'])]
        assert len({m for _,m in c})==1,(n,c); S.append((*c[0],rx))
MRX={'AAC 762':'762.?SDN','Saker':'Saker','SOCOM-556 RC2':'SOCOM-?556','51T':'51T','RED':'Fortis RED','SF3P':'SF3P','AAC 5.56':'AAC 5.56','NT-4':'KAC','M4SD':'M4SD','Hybrid':'Hybrid 46','Ultra':'Ultra','KX3':'KX3','VP-09':'VP-09','Warden':'Warden','QDC 3':'QDC 3'}
Mz=[]
for k,m in ZD:
    if k[0]=='mk18.esp' and 'KAC' in O[k]['full']: continue
    sp='A' if k[0]=='tactical acr.esp' else 'K' if k[0]=='mk18.esp' else 'S' if 'uppressor]' in O[k]['full'] else 'B'
    rx=next(v for n,v in MRX.items() if n in O[k]['full']); Mz.append((k,m,rx,sp,'uppress' in O[k]['full']))
# hosts: rail (x,y,z) for each sight slot; thread (x,y,z) at the barrel whose P-Muzzle is 0
RAIL={('aac_honeybadger.esp','ap_gun_Scope'):(.27,8.5,6.78),('combinedarmsexpack.esp','ap_gun_Scope'):(0,5.0,6.30),('mk18.esp','ap_MK18_Scope'):(.26,8.0,6.70),
('mw1mike4.esp','ap_MWIMike4_Scope'):(.38,3.7,6.25),('mwiim4.esp','ap_MWIIM4_Scope'):(.36,8.0,6.27),('mwiiiacharlie.esp','ap_MWIIIacharlie_Scope'):(.37,9.3,7.63),
('mwiistango25.esp','ap_MWIIstango25_Scope'):(.37,4.8,6.27),('mwiistango25.esp','ap_MWIIstango25_ScopeI'):(.37,5.6,7.02),
('ru556.esp','ap_RU556_Scope'):(.28,7.6,6.72),('tactical acr.esp','ap_ACR_Sight'):(.27,8.2,7.40),('wzxm4.esp','ap_WZXM4_Scope'):(.28,6.8,6.70),('wzxm4.esp','ap_M16_WZXM4_Scope'):(.28,6.8,9.80)}
THREAD={'aac_honeybadger.esp':(.27,21.6,4.39),'bo24coslo.esp':(.65,40.1,5.5),'combinedarmsexpack.esp':(0,0,0),'mk18.esp':(.26,30.76,4.43),'mw1mike4.esp':(.61,32.95,3.89),
'mwiiiacharlie.esp':(.67,46.69,4.25),'mwiim4.esp':(.6,35.3,3.97),'mwiistango25.esp':(.69,47.12,3.79),'ru556.esp':(.28,28.06,4.47),'tactical acr.esp':(.27,30.53,4.42),'wzxm4.esp':(.52,30.85,4.34)}
SUPONLY={'ru556.esp'}   # its barrels end in a fixed flash hider that only a suppressor covers
def reps(p): return [w for w in HOSTS if w[0]==p]
def slotof(p,t):
    return next(iter(Counter(O[k]['ap'] for w in reps(p) for k in FIT[w] if k in C and cat(O[k]['apn'])==t).most_common(1)),(None,))[0]
if __name__=='__main__':
    print(len(S),len(Mz))
    for p in THREAD:
        w=reps(p)[0]; a=slotof(p,'muzzle'); print(p,a and next(O[k]['apn'] for k in O if O[k]['ap']==a),slotof(p,'mag') and next(O[k]['apn'] for k in O if O[k]['ap']==slotof(p,'mag')),Counter(tuple(kw(x) for x in O[k]['mk']) for k in FIT[w] if k in C and O[k]['ap']==a))
    q=pts('meshes/warfightersworkshop/mwr/m4a1/muzzle.nif'); print('mwr muzzle',q.min(0),q.max(0),slc(q,q[:,1].min(),q[:,1].min()+.4)) if len(q) else print('mwr none')
    # rotation of native points
    for w in HOSTS:
        for pt in('p-scope','p-muzzle','p-brake'):
            for m,k in modelsof(w,pt).items():
                n=next(x for x in mo(m)[1] if x[1].lower()==pt); 
                if abs(np.array(n[2][0])-np.array([1,0,0,0])).max()>1e-3: print('rotated',m,n)
