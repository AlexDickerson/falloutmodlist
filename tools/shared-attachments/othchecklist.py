"""Writes the game check list and the picture list of IronManSharedOthers.esp"""
from othplug import *
from meshes import Nif
LIST=pickle.load(open('/tmp/othlist.pkl','rb'))[0]; PL='IronManSharedOthers.esp'; KIND={'Sight':'sight','Muzzle':'muzzle','Foregrip':'foregrip'}; CASE=lambda k:[info[k[0]][0],'%06X'%k[1]]; _P={}
def pts(m):
    if m not in _P:
        f=OUTO+m; n=Nif(open(f,'rb').read()) if os.path.exists(f) else None; _P[m]={x[1] for x in n.parents()} if n and n.find('BSConnectPoint::Parents') else set()
    return _P[m]
G=[]; series=[]
for g in dict.fromkeys(x[0] for x in LIST):
    w=GUN[g]; runs=defaultdict(list)
    for x in [x for x in LIST if x[0]==g]:
        # what offers the slot and carries the point goes on first: nothing special if the gun or a default part does
        d=dfl(g,x[5]); extra=tuple(k for k in d if k not in default(w)); runs[extra].append(x)
    for j,(extra,ps) in enumerate(runs.items()):
        kk='others-%s%s'%(re.sub(r'\W+','-',(W[w]['full']+' '+w[0].split('.')[0]).lower()).strip('-'),'' if j==0 else '-%d'%(j+1)); d=dfl(g,ps[0][5])
        first_=[CASE(y) for y in d if y in C and O[y]['model'] and y not in extra and any(p.startswith('P-IM_') for p in pts(mp(O[y]['model'])))]+[CASE(y) for y in extra if y in C]
        G.append(dict(key=kk,name=W[w]['full'],plugin=info[w[0]][0],id='%06X'%w[1],first=first_,parts=[dict(id='%06X'%x[2],name=x[3],kind=KIND[x[1]],plugin=PL) for x in ps]))
        kinds=defaultdict(list); [kinds[x[1]].append(x) for x in ps]; dots=[x for x in kinds['Sight'] if not re.search('HAMR|ACOG|Specter|BRAVO|/m200/',x[3]+x[4])]; mags=[x for x in kinds['Sight'] if x not in dots]
        for q,sg in enumerate([dots[len(dots)//2:][:1],mags[-1:]] if kinds['Sight'] else [[]]):
            sel=sg+[v[(q*(len(v)//2)+1)%len(v)] for t,v in kinds.items() if t!='Sight' and v]
            if not sel: continue
            series.append(dict(item=kk,subject=', '.join(re.sub(r'^\[.*?\] |^\w+ - ','',x[3]) for x in sel),gun=[info[w[0]][0],'%06X'%w[1]],parts=first_+[[PL,'%06X'%x[2]] for x in sel],poses=(['hip','aimed'] if sg else ['hip'])+(['side'] if q==0 else [])))
assert len({g['key'] for g in G})==len(G),[k for k,n in Counter(g['key'] for g in G).items() if n>1]
H_='/root/falloutmodlist/tools/'; json.dump(G,open(H_+'game-checks/extra/shared_others.json','w'),indent=1); json.dump(series,open(H_+'shared-attachments/others-pictures.json','w'),indent=1)
print(len(G),'guns',sum(len(g['parts']) for g in G),'parts',len(series),'series',sum(len(s['poses']) for s in series),'pictures'); 
for g in G: print(g['key'],g['first'],len(g['parts']))
# every long scope on two or three rifles, for judging the see-through view
LONGS='NXS|ATACR|Mark 4|Razor HD|Hensoldt'; seen=Counter(); scopes=[]
for w_ in('RytecAMR','L96A1','McMillanCS5','Remington700','AlphacccaMike14'):
    for g in G:
        if not g['plugin'].startswith(w_): continue
        for p in g['parts']:
            m=re.search(LONGS,p['name'])
            if m and seen[m.group()]<3: seen[m.group()]+=1; scopes.append(dict(item=g['key'],subject=re.sub(r'^\[.*?\] ','',p['name']),gun=[g['plugin'],g['id']],parts=g['first']+[[PL,p['id']]],poses=['aimed','side']))
json.dump(scopes,open(H_+'shared-attachments/scopes-pictures.json','w'),indent=1); print('scopes',dict(seen),len(scopes))
