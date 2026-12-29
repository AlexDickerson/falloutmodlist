"""Packs IronManSharedPistols.esp and IronManSharedAK.esp with their models, and lists what each model was made from."""
import hashlib,os,zipfile,glob,shutil,pickle
from pistsheet import mp,O
tsv={}
for f in glob.glob('/mnt/user-data/uploads/Stream Work/Shared Attachments/results*/raw*.tsv'):
    for l in open(f):
        a=l.rstrip('\n').split('\t')
        if len(a)>1: tsv[a[0]]=a[1]
R='/mnt/project-files/shared-attachments/ready-ak-pistols/'; os.makedirs(R,exist_ok=True); md=lambda b: hashlib.md5(b).hexdigest(); src={}
for d in pickle.load(open('/tmp/pist.pkl','rb'))[0].values(): src.update({x[2]:mp(O[x[1]]['model']) for x in d})
for kind,d in pickle.load(open('/tmp/aks.pkl','rb'))[0].items(): src.update({x[3]:mp(O[x[2]]['model']) for x in d} if kind=='Mag' else {x[2]:mp(O[x[1]]['model']) for x in d})
z=None; zs=[]; miss=[]
with open(R+'sources.tsv','w') as t:
    t.write('file\tmd5\tmade from\tits mod\tits md5\n')
    for D in('/tmp/modp/','/tmp/moda/'):
        for p in sorted(os.path.relpath(os.path.join(a,f),D) for a,_,c in os.walk(D) for f in c if f.endswith('.nif')):
            s=src.get(p,p); assert (p in src)==('/shared/' in p),p; b=open(D+p,'rb').read(); miss+=[s]*(s not in tsv); t.write('\t'.join([p,md(b),s,tsv.get(s,'?'),md(open('/tmp/raw/'+s,'rb').read())])+'\n')
            if z is None or z.fp.tell()>18e6:
                if z: z.close()
                zs.append(R+'models-%d.zip'%(len(zs)+1)); z=zipfile.ZipFile(zs[-1],'w',zipfile.ZIP_DEFLATED)
            z.write(D+p,p)
z.close()
for D,e in(('/tmp/modp/','IronManSharedPistols.esp'),('/tmp/moda/','IronManSharedAK.esp')): shutil.copyfile(D+e,R+e)
print('no mod known for',miss)
for n in sorted(os.listdir(R)): b=open(R+n,'rb').read(); print(n,len(b),md(b))
print(sum(len(zipfile.ZipFile(x).namelist()) for x in zs),'models')
