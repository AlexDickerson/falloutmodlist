"""Writes the game check list and the picture list of a shared plugin: pairchecklist.py pistols | ak"""
import sys; WHICH=sys.argv[1]
if WHICH=='ak':
    from aksheet import *
    LIST=pickle.load(open('/tmp/aklist.pkl','rb'))[0]; DIR,PL='/tmp/moda/','IronManSharedAK.esp'; fam={'M':('M','MA','M7'),'Z7':('Z7','Z2')}; GUN=AK; df=dflt
    guns=lambda g,kind: [f for f in fam.get(g,(g,)) if not(kind=='Stock' and f=='Z2' and g=='Z7')]+(['Z7','Z2'] if g=='Z1' and kind=='PGrip' else [])
    CHILD=CH
else:
    from pistsheet import *
    LIST=pickle.load(open('/tmp/pistlist.pkl','rb'))[0]; DIR,PL='/tmp/modp/','IronManSharedPistols.esp'; GUN=WN; df=dflt; guns=lambda g,kind:(g,); CHILD={'Sight':'Sight','Supp':'Muzzle','Brake':'Muzzle','Light':'Under','Laser':'Under'}
import json
from meshes import Nif
KIND=dict(Stock='stock',PGrip='grip',Supp='muzzle',Brake='muzzle',Side='sight',Top='sight',Sight='sight',Vert='foregrip',Laser='device',Light='device',Mag='magazine')
CASE=lambda k:[info[k[0]][0],'%06X'%k[1]]; _P={}
def pts(m):
    if m not in _P:
        f=DIR+m; n=Nif(open(f,'rb').read()) if os.path.exists(f) else None; _P[m]={x[1] for x in n.parents()} if n and n.find('BSConnectPoint::Parents') else set()
    return _P[m]
by=defaultdict(list)
for x in LIST:
    for f in guns(x[0],x[1]): by[f].append(x)
G=[]; series=[]
for f,l in by.items():
    w=GUN[f]; runs=defaultdict(list); d=[x for x in df(w)]
    for x in l:
        ap=O[x[5]]['ap']; pt='P-IM_'+CHILD.get(x[1],'-')
        good=lambda k: x[1]=='Mag' or pt in pts(mp(O[k]['model'])) if O[k]['model'] else False
        # what offers the slot and carries the point: nothing special if the gun or a default part does
        if ap in W[w]['slots'] or any(ap in O[y]['slots'] for y in d if O[y]['ap']!=ap): runs[None].append(x); continue
        z=[k for k in sorted(FIT[w]) if k in C and O[k]['model'] and ap in O[k]['slots']]; z=[k for k in z if good(k)] or z      # the point can sit on the body while another frame offers the slot
        assert z,(f,x[3]); runs[z[0]].append(x)
    for j,(k,ps) in enumerate(runs.items()):
        kk='%s-%s%s'%(WHICH,re.sub(r'\W+','-',(W[w]['full']+' '+w[0].split('.')[0]).lower()),'' if j==0 else '-%d'%(j+1)); first_=[CASE(k)] if k else []
        # new copies come with random parts, so the default ones that carry our points go on first
        first_=[CASE(y) for y in d if O[y]['model'] and y in C and (not k or O[y]['ap']!=O[k]['ap']) and any(p.startswith('P-IM_') for p in pts(mp(O[y]['model'])))]+first_
        G.append(dict(key=kk,name=W[w]['full'],plugin=info[w[0]][0],id='%06X'%w[1],first=first_,parts=[dict(id='%06X'%x[2],name=x[3],kind=KIND[x[1]],plugin=PL) for x in ps]))
        kinds={}
        for x in ps: kinds.setdefault({'muzzle':'m','sight':'s','device':'d'}.get(KIND[x[1]],KIND[x[1]]),[]).append(x)
        for q in range(3 if len(kinds)>1 else 2):
            sel=[v[(q*(len(v)//3 or 1)+i)%len(v)] for i,v in enumerate(kinds.values())]
            series.append(dict(item=kk,subject=', '.join(re.sub(r'^\[.*?\] |^\w+ - ','',x[3]) for x in sel),gun=[info[w[0]][0],'%06X'%w[1]],parts=first_+[[PL,'%06X'%x[2]] for x in sel],poses=(['hip','aimed'] if 's' in kinds else ['hip'])+['side']*(q==0)+['reload']*(q==0 and 'magazine' in kinds and WHICH=='ak')))
H_='/root/falloutmodlist/tools/'; json.dump(G,open(H_+'game-checks/extra/shared_%s.json'%WHICH,'w'),indent=1); json.dump(series,open(H_+'shared-attachments/%s-pictures.json'%WHICH,'w'),indent=1)
print(len(G),'guns',sum(len(g['parts']) for g in G),'parts',len(series),'series'); 
for g in G: print(g['key'],g['first'],len(g['parts']))
