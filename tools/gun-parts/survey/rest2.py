from w import *
DF,A,B,J=pickle.load(open('Z.pkl','rb'))
un=lambda s:(s.rsplit(':',1)[0],int(s.rsplit(':',1)[1],16))
need=set()
for k,(q,d) in DF.items():
    need.add(nm(W[k]['first'] or W[k]['world'])); need|={nm(M[m]['model']) for m in d if M[m]['model']}
for s,x in J['parts'].items():
    m=un(s)
    if x['g'] and m in M and M[m]['model']: need.add(nm(M[m]['model']))
need=sorted(n for n in need if n+'.pickle' not in models.where)
print(len(need),need[:5],collections.Counter(n.split('/')[1] for n in need).most_common(12))
open('/mnt/project-files/gun-sounds/barrels/missing-models.txt','w',newline='\n').write('\n'.join(need)+'\n')
