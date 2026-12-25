from sh1 import *
import zipfile
U="/mnt/user-data/uploads/Stream Work/Gun Positions/"
have={n.replace("meshes/meshes/","meshes/").replace('.pickle','') for z in("results/models.zip","results extra/models.zip") for n in zipfile.ZipFile(U+z).namelist()}
AK={'mw1akilo47.esp','zenit.esp','aks of the wasteland.esp','am17.esp','combinedarmsnv.esp','dlcnukaworld.esm','[cod]bo6_aeasy.esp','schotel22.esp','escape from boston - fn scar-l.esp','escape from boston - g36.esp','g36complex.esp','ak5c.esp','[cod]sig-family.esp'}
mp=lambda n:("meshes/"+n.lower().replace('\\','/')).replace("meshes/meshes/","meshes/")
need=set();n=0
for w in GUNS:
    if w in AG or w[0] in AK and any(x in W[w]['full'] for x in('AK','Type 56','AKM','RPK','Handmade Rifle','AM-17','AEK','SCAR','G36','Ak 5','SIG SG')):
        n+=1
        for k in FIT[w]:
            if O[k]['model'] and (k in C or w in used.get(k,())): need.add(mp(O[k]['model']))
miss=sorted(need-have); print(n,len(need),len(miss))
import os; os.makedirs('/mnt/project-files/shared-attachments',exist_ok=True)
open('/mnt/project-files/shared-attachments/models.txt','w',newline='\n').write('\n'.join(miss))
