"""Packs the finished mod and a list of what each model was made from."""
import hashlib,os,zipfile
from meshes import *
import shareplug; shareplug.magmodels()
tsv={}
for f in ('results/raw.tsv','results2/raw.tsv','results3/raw.tsv'):
    for l in open('/mnt/user-data/uploads/Stream Work/Shared Attachments/'+f):
        a,b=l.rstrip('\n').split('\t')[:2]; tsv[a]=b
R='/mnt/project-files/shared-attachments/ready-magazines/'; os.makedirs(R,exist_ok=True); md=lambda b: hashlib.md5(b).hexdigest()
with open(R+'sources.tsv','w') as t, zipfile.ZipFile(R+'models-1.zip','w',zipfile.ZIP_DEFLATED) as z1, zipfile.ZipFile(R+'models-2.zip','w',zipfile.ZIP_DEFLATED) as z2, zipfile.ZipFile(R+'models-magazines.zip','w',zipfile.ZIP_DEFLATED) as z3:
    t.write('file\tmd5\tmade from\tits mod\tits md5\n')
    for p,(d,src) in sorted(FILES.items()):
        assert open('/tmp/mod/'+p,'rb').read()==d; t.write('\t'.join([p,md(d),src,tsv[src],md(raw(src))])+'\n'); (z3 if '/shared/mags/' in p else z1 if z1.fp.tell()<17.5e6 else z2).write('/tmp/mod/'+p,p)
shutil.copyfile('/tmp/mod/IronManSharedParts.esp',R+'IronManSharedParts.esp')
for n in sorted(os.listdir(R)): b=open(R+n,'rb').read(); print(n,len(b),md(b))
