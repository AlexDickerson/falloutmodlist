from m import *
print(M[default(list(G)[0])[2]])
c=collections.Counter(); R={}
for k in G:
    try: b=gun(k,default(k))
    except Exception as e: print('ERR',k,e);continue
    if not b: c['none']+=1;continue
    R[k]={n:v[1] for n,v in b[1].items()}
    # nodes of base
    base=models(nm(W[k]['first'] or W[k]['world']))
    for n,v in base[3].items(): R[k].setdefault('node:'+n.lower(),v[1])
    for n in {x for x in R[k]}: c[n]+=1
pickle.dump(R,open('R.pkl','wb'))
print(len(R),c.most_common(60))
