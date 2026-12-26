"""Brand counts and tables: brands-report.tsv, products.tsv, parts.tsv (old name, brand, new name), loose-items.tsv"""
from t1 import *
import norm
T,res,N,L,w=pickle.load(open('/root/w/names/names.pkl','rb'))
KIND={n:t for n,t,p,_ in norm.BRANDS};D='/mnt/project-files/attachment-names/'
B=defaultdict(list)
for k in T:
    br=set(res[k]['brands'])|{n for n,t,p,_ in norm.BRANDS if T[k] in('ammo','paint','perk','reticle','legendary','charm') and p.search(O[k]['full'])}
    for b in br: B[b].append(k)
gun=lambda ks:{W[x]['full'] for k in ks for x in FW.get(k,[]) if W[x]['full'].strip()}
KN=dict(sight='sights',ironsight='sights',muzzle='muzzles',suppressor='muzzles',rail='rail parts',laser='lights and lasers',foregrip='foregrips',bipod='bipods',pistolgrip='grips',grip='grips',magazine='magazines',stock='stocks',barrel='barrels',handguard='handguards',mount='mounts',receiver='receivers',cover='covers',paint='paint',ammo='ammo parts',other='other',trigger='triggers',legendary='legendary effects',perk='perk parts',reticle='reticles',magnification='sights',dial='settings')
kd=lambda k:'laser' if re.search('Laser|Flashlight',N[k]) else 'foregrip' if re.search('Foregrip',N[k]) else res[k]['kind']
rows=[]
for b,ks in B.items():
    cr=[k for k in ks if C[k]];ty=Counter(KN.get(kd(k),kd(k)) for k in (cr or ks))
    ex=[f'{a} → {n}' for (a,n),_ in Counter((O[k]['full'],N[k]) for k in (cr or ks)).most_common(2)]
    rows.append([b,KIND[b],', '.join(t for t,_ in ty.most_common(3)),len(ks),len(cr),len(gun(ks)),len({N[k] for k in ks}),' | '.join(ex)])
rows.sort(key=lambda r:(-r[4],-r[3]))
if __name__=='__main__':
    wr=lambda f,h,rs:open(D+f,'w').write('\n'.join('\t'.join(str(c).replace('\t',' ').replace('\n',' ') for c in r) for r in [h]+rs)+'\n')
    wr('brands-report.tsv',['brand','kind','part types','parts','at the workbench','guns','different products','examples'],rows)
    pr=[]
    for b,ks in B.items():
        for n,c in Counter(N[k] for k in ks).items():
            q=[k for k in ks if N[k]==n];pr.append([b,n,KN.get(kd(q[0]),kd(q[0])),c,len(gun(q))])
    wr('products.tsv',['brand','name in game now','part type','parts','guns'],sorted(pr))
    wr('parts.tsv',['plugin','form id','type','at the workbench','brands','old name','new name'],sorted([k[0],'%06X'%k[1],T[k],'yes' if C[k] else 'no','; '.join(res[k]['brands']),O[k]['full'],N[k]] for k in T))
    from names import mname
    wr('loose-items.tsv',['plugin','form id','old name','new name'],sorted([l[0],'%06X'%l[1],mname(l),n] for l,n in L.items()))
    print(len(rows),'brands',Counter(r[1] for r in rows),'parts with a brand',len({k for v in B.values() for k in v}),'products',len(pr))
    for r in rows: print(*r[:7],r[7][:110],sep=' | ')
    print('unused',[n for n in KIND if n not in B])
