from w import *
import json
J=json.load(open('/mnt/user-data/uploads/Stream Work/Gun Sounds/fit.json'))
un=lambda s:(s.rsplit(':',1)[0],int(s.rsplit(':',1)[1],16))
DF={}
for q in J['guns']:
    k=un(q['k']); out={}
    for m in map(un,q['d']):
        if m not in M: continue
        x=M[m]
        if not x['inc'] and (x['ap'] not in out or x['model'] and not M[out[x['ap']]]['model']): out[x['ap']]=m
    if k in W: DF[k]=(q,list(out.values()))
print('guns',len(J['guns']),'with records',len(DF))
A={};B={};err=0
for k,(q,d) in DF.items():
    try: A[k]=length(k,d)
    except Exception as e: A[k]=None;err+=1
for s,x in J['parts'].items():
    m=un(s)
    if m not in M or not M[m]['model']: continue
    ok=nm(M[m]['model'])+'.pickle' in models.where
    for g_ in x['g']:
        k=un(g_)
        if k not in DF: continue
        if not ok: B[k,m]='nomodel';continue
        try: B[k,m]=length(k,[p for p in DF[k][1] if M[p]['ap']!=M[m]['ap']]+[m])
        except Exception as e: B[k,m]=None;err+=1
pickle.dump((DF,A,B,J),open('Z.pkl','wb'))
print('err',err,'default ok',sum(bool(v and v[0]) for v in A.values()),'nocasing',sum(v is not None and v[0] is None for v in A.values()),'none',sum(v is None for v in A.values()))
c=collections.Counter('nomodel' if v=='nomodel' else 'none' if v is None else 'nocasing' if v[0] is None else 'ok' for v in B.values());print('pairs',c)
fam=collections.defaultdict(list)
for k,v in A.items():
    if v and v[0]: fam[DF[k][0]['f']].append(v[0])
for f,v in fam.items(): print(f,len(v),np.percentile(v,[5,25,50,75,95]).round())
for k in list(DF):
    if DF[k][0]['n'] in('M4A1','HK MP5','Hunting Rifle','10mm Pistol','M1911','Remington 700','Combat Shotgun','.44','SVT-40','Mk 18','Glock 19'):
        print('##',DF[k][0]['n'],k[0],A[k] and A[k][0] and round(A[k][0]),[(M[m]['full'] or M[m]['ed'],round(v[0]) if v and v!='nomodel' and v[0] else v and v[2] if v!='nomodel' else v) for (kk,m),v in B.items() if kk==k][:14])
