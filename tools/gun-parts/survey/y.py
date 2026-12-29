from w import *
have=lambda m:nm(M[m]['model'])+'.pickle' in models.where
al=[m for m in M if isbar(m) and M[m]['model']]
need=sorted({nm(M[m]['model']) for m in al if not have(m)})
print(len([m for m in M if isbar(m)]),len(al),len(need))
aps={M[m]['ap'] for k in G for m in default(k)}
need2=sorted({nm(M[m]['model']) for m in al if not have(m) and (M[m]['ap'] in aps)})
print(len(need2)); import os
os.makedirs('/mnt/project-files/gun-sounds/barrels',exist_ok=True)
open('/mnt/project-files/gun-sounds/barrels/barrel-models.txt','w',newline='\n').write('\n'.join(need))
