from w import *
DF,A,B,J=pickle.load(open('Z.pkl','rb'))
bad=[k for k in DF if not(A[k] and A[k][0] and A[k][0]>5)]
seen=set()
for k in sorted(bad,key=lambda k:(DF[k][0]['f'],DF[k][0]['n'])):
    q,d=DF[k]
    b0=nm(W[k]['first'] or W[k]['world']);sg=(b0,tuple(sorted(map(str,d))))
    miss=[M[m]['ed'] for m in d if M[m]['model'] and nm(M[m]['model'])+'.pickle' not in models.where]
    if b0+'.pickle' not in models.where: print(q['f'],q['n'],k[0],'BASE MISSING',b0);continue
    b,p=points(k,d)
    n={x:np.round(p[x][-1][1],1).tolist()[1:] for x in('p-projectilenode','p-muzzle','p-mag','p-barrel','p-casing','p-receiver') if p[x]}
    sh=[s for s in b[0] if not s.effect]
    cyl=[(s.name[:22],round(s.points[:,1].min(),1),round(s.points[:,1].max(),1)) for s in sh if re.search('cyl|drum|chamb',s.name+(s.part if s.part=='base' else M[s.part]['ed']),re.I)][:3]
    print(q['f'],q['n'],k[0][:18],'miss',miss[:3],n,cyl,'ymax',round(max([s.points[:,1].max() for s in sh] or [0]),1))
