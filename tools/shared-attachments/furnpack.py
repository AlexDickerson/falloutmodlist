"""Packs both plugins and every model, with a list of what each model was made from."""
import hashlib,os,zipfile,glob,shutil
os.environ.setdefault('PYTHONHASHSEED','0')
tsv={}
for f in glob.glob('/mnt/user-data/uploads/Stream Work/Shared Attachments/results*/raw*.tsv'):
    for l in open(f):
        a=l.rstrip('\n').split('\t')
        if len(a)>1: tsv[a[0]]=a[1]
import shareplug as sp, guards, furnbuild
from meshes import FILES,raw
sp.solve_all(); sp.magmodels(); furnbuild.allmodels(); guards.build_guards()
R='/mnt/project-files/shared-attachments/ready-furniture/'; os.makedirs(R,exist_ok=True); md=lambda b: hashlib.md5(b).hexdigest()
on=set(os.path.relpath(os.path.join(a,f),'/tmp/mod') for a,_,c in os.walk('/tmp/mod') for f in c if f.endswith('.nif')); assert on==set(FILES),(len(on),len(FILES),list(on^set(FILES))[:5])
zs=[]; z=None; miss=0
with open(R+'sources.tsv','w') as t:
    t.write('file\tmd5\tmade from\tits mod\tits md5\n')
    for p,(d,src) in sorted(FILES.items()):
        assert open('/tmp/mod/'+p,'rb').read()==d,p; miss+=src not in tsv; t.write('\t'.join([p,md(d),src,tsv.get(src,'?'),md(raw(src))])+'\n')
        if z is None or z.fp.tell()>18e6: 
            if z: z.close()
            zs.append(R+'models-%d.zip'%(len(zs)+1)); z=zipfile.ZipFile(zs[-1],'w',zipfile.ZIP_DEFLATED)
        z.write('/tmp/mod/'+p,p)
z.close()
for e in('IronManSharedParts.esp','IronManSharedFurniture.esp'): shutil.copyfile('/tmp/mod/'+e,R+e)
print('no mod known for',miss)
for n in sorted(os.listdir(R)): b=open(R+n,'rb').read(); print(n,len(b),md(b))
