"""Packs IronManSharedOthers.esp with its models, and lists what each model was made from."""
import hashlib,zipfile,glob,shutil
from oth import *
md=lambda b: hashlib.md5(b).hexdigest(); tsv={}
for f in glob.glob('/mnt/user-data/uploads/Stream Work/Shared Attachments/results*/raw*.tsv'):
    for l in open(f):
        a=l.rstrip('\n').split('\t')
        if len(a)>1: tsv[a[0]]=a[1]
R='/mnt/project-files/shared-attachments/ready-others/'; os.makedirs(R,exist_ok=True); [os.remove(x) for x in glob.glob(R+'*')]
NEWD,PT_=pickle.load(open('/tmp/oth.pkl','rb')); src={m:mp(O[k]['model']) for (t,k),m in NEWD.items()}; z=None; zs=[]
with open(R+'sources.tsv','w') as t:
    t.write('file\tmd5\tmade from\tits mod\tits md5\n')
    for p in sorted(os.path.relpath(os.path.join(a,f),OUTO) for a,_,c in os.walk(OUTO) for f in c if f.endswith('.nif')):
        s=src.get(p,p); assert (p in src)==('/shared/' in p),p; b=open(OUTO+p,'rb').read(); t.write('\t'.join([p,md(b),s,tsv.get(s,'?'),md(open(RAW+s,'rb').read())])+'\n')
        if z is None or z.fp.tell()>18e6:
            if z: z.close()
            zs.append(R+'models-%d.zip'%(len(zs)+1)); z=zipfile.ZipFile(zs[-1],'w',zipfile.ZIP_DEFLATED)
        z.write(OUTO+p,p)
z.close(); shutil.copyfile(OUTO+'IronManSharedOthers.esp',R+'IronManSharedOthers.esp'); print('no mod known for',sum('\t?\t' in l for l in open(R+'sources.tsv')))
for n in sorted(os.listdir(R)): b=open(R+n,'rb').read(); print(n,len(b),md(b))
print(sum(len(zipfile.ZipFile(x).namelist()) for x in zs),'models')
