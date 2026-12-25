from plan_ import *
for w in HOSTS:
    print('=====',W[w]['full'],w[0])
    for pt in('p-scope','p-sights','p-muzzle','p-brake','p-mag'):
        for m,k in modelsof(w,pt).items():
            y=mo(m); p=next(p for p in y[1] if p[1].lower()==pt)
            b=[q for q in y[1] if q[1].lower().startswith('p-') and q[1].lower()!=pt]
            print('  ',pt,m[7:].split('/')[-1],O[k[0]]['full'],[c.lower() for c in y[2]],'parent',p[0],np.round(p[2][1],2).tolist(),'sc',round(float(p[2][2]),2), 'n',len(k))
