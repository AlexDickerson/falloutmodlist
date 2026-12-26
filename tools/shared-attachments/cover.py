from meshes import *
miss=defaultdict(set)
for w in HOSTS:
    if w[0]=='bo24coslo.esp': pass
    for k in FIT[w]:
        m=O[k]['model'] and mp(O[k]['model'])
        if not m or m in edits: continue
        y=mo(m)
        if y is None: 
            if re.search('eceiver|Barrel|StockAtt',O[k]['apn']): miss[w[0],'not measured'].add((O[k]['full'],m.split('/')[-1],k in C))
            continue
        if any(p[1].lower() in('p-scope','p-muzzle','p-brake') for p in y[1]): miss[w[0],'no point'].add((O[k]['full'],m.split('/')[-1],k in C))
for k,v in miss.items(): print(k,sorted(v,key=str)[:12],len(v))
