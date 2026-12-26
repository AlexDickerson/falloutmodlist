"""Writes shared_furniture.json for the game check, and furniture-pictures.json for the pictures."""
from furnplan import *
import json,pickle,struct
from meshes import Nif
from recs import key
LIST,_=pickle.load(open('/tmp/furnlist.pkl','rb')); HOSTAT=pickle.load(open('/tmp/furnmodels.pkl','rb'))[2]
PL='IronManSharedFurniture.esp'; HERE='/root/falloutmodlist/tools/'
KIND=dict(Stock='stock',PGrip='grip',FgV='foregrip',FgA='foregrip',DevR='device',DevL='device',DevU='device',Guard='handguard')
CASE=lambda k: [info[k[0]][0],'%06X'%k[1]]
def points(m):
    f='/tmp/mod/'+m
    if not os.path.exists(f): return set()      # every model that carries our points is in the mod
    n=Nif(open(f,'rb').read()); return {x[1] for x in n.parents()} if n.find('BSConnectPoint::Parents') else set()
def carrier(w,kinds):
    """the workbench part of this gun that offers the most of these slots and carries our points for them"""
    best=((),None)
    for k in sorted(FIT[w]):
        if k not in C or not O[k]['model']: continue
        got=[x for x in kinds if 'P-IM_'+x in PTS(mp(O[k]['model'])) and (SLOT[w[0],x] in O[k]['slots'] or SLOT[w[0],x] in W[w]['slots'])]
        if len(got)>len(best[0]): best=(got,k)
    if best[1]: return best
    for k in default(w):      # some guns' barrels have no recipe because there is only one, or the slot is on the receiver
        got=[x for x in kinds if O[k]['model'] and 'P-IM_'+x in PTS(mp(O[k]['model'])) and (SLOT[w[0],x] in O[k]['slots'] or SLOT[w[0],x] in W[w]['slots'] or any(SLOT[w[0],x] in O[y]['slots'] for y in default(w)))]
        if len(got)>len(best[0]): best=(got,k)
    return best
_P={}
def PTS(m): return _P.setdefault(m,points(m))
SLOT={(h,kind):O[own]['ap'] for h,kind,i,full,m,own,d in LIST}
G=[]; series=[]
for h in dict.fromkeys(x[0] for x in LIST):
    for wi,w in enumerate(reps(h)):
        mine=[x for x in LIST if x[0]==h]; kinds=[k for k in KIND if any(x[1]==k for x in mine)]
        left=[k for k in kinds if k[:2] in('Fg','De')]; runs=[]
        while left:
            got,k=carrier(w,left)
            if not got: print('NO CARRIER',W[w]['full'],left); break
            runs.append((got,k)); left=[x for x in left if x not in got]
        rest=[k for k in kinds if k[:2] not in('Fg','De')]
        if not runs: runs=[([],None)]
        # stocks and grips first, then what sits on the handguard, handguards last because they carry the other slots
        for j,(got,k) in enumerate(runs):
            ks=([x for x in rest if x!='Guard'] if j==0 else [])+got+(['Guard'] if j==0 and 'Guard' in rest else [])
            key_='furniture-'+re.sub(r'\W+','-',W[w]['ed'] if len(reps(h))>1 else h.replace('.esp',''))+('' if j==0 else '-%d'%(j+1))
            parts=[dict(id='%06X'%x[2],name=x[3],kind=KIND[x[1]],plugin=PL) for kk in ks for x in mine if x[1]==kk]
            first=[CASE(k)] if k else []; G.append(dict(key=key_,name=W[w]['full'],plugin=info[h][0],id='%06X'%w[1],first=first,parts=parts)); print(key_,W[w]['full'],k and O[k]['full'],ks,len(parts))
            if wi: continue
            # pictures: one of every kind, a different one in each, until every handguard and foregrip shape was on this gun at least once
            by={kk:[x for x in mine if x[1]==kk] for kk in ks}; n=4 if j==0 else 2
            for q in range(n):
                ps=[]; use=[kk for kk in ks if not(kk=='FgA' and 'FgV' in ks and q%2==0) and not(kk=='FgV' and 'FgA' in ks and q%2)]
                g=[by['Guard'][q*3%len(by['Guard'])]] if 'Guard' in by else []
                ps=[[PL,'%06X'%x[2]] for x in g] if g else first
                sel=[by[kk][(q*5+hash_)%len(by[kk])] for hash_,kk in enumerate(use) if kk!='Guard']
                series.append(dict(item=key_,subject=', '.join(re.sub(r'^\[.*?\] ','',x[3]) for x in g+sel),gun=[info[h][0],'%06X'%w[1]],parts=ps+[[PL,'%06X'%x[2]] for x in sel],poses=['hip','aimed','side'] if q==0 else ['hip']))
json.dump(G,open(HERE+'game-checks/extra/shared_furniture.json','w'),indent=1); json.dump(series,open('furniture-pictures.json','w'),indent=1); print(len(G),sum(len(g['parts']) for g in G),len(series),series[0])
