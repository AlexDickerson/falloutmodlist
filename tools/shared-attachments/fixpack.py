"""Packs only what changed against the build in the game: fixpack.py OLD OUT. OLD is a folder with the live mod's files."""
import hashlib,os,sys,zipfile,glob,shutil
os.environ.setdefault('PYTHONHASHSEED','0')
OLD,R=sys.argv[1],sys.argv[2]+'/'; NEW='/tmp/mod/'; tsv={}
for f in glob.glob('/mnt/user-data/uploads/Stream Work/Shared Attachments/results*/raw*.tsv'):
    for l in open(f):
        a=l.rstrip('\n').split('\t')
        if len(a)>1: tsv[a[0]]=a[1]
import shareplug as sp, guards, furnbuild
from meshes import FILES,raw
sp.solve_all(); sp.magmodels(); furnbuild.allmodels(); guards.build_guards(); os.makedirs(R,exist_ok=True); md=lambda b: hashlib.md5(b).hexdigest()
on={os.path.relpath(os.path.join(a,f),NEW) for a,_,c in os.walk(NEW) for f in c if f.endswith('.nif')}; assert on==set(FILES),list(on^set(FILES))[:5]
was={os.path.relpath(os.path.join(a,f),OLD) for a,_,c in os.walk(OLD) for f in c if f.endswith('.nif')}; assert not was-on,sorted(was-on)
ch=[p for p in sorted(on) if p not in was or open(OLD+'/'+p,'rb').read()!=open(NEW+p,'rb').read()]
with open(R+'sources.tsv','w') as t,open(R+'changed.tsv','w') as c,zipfile.ZipFile(R+'models-fixes.zip','w',zipfile.ZIP_DEFLATED) as z:
    for h in(t,c): h.write('file\tmd5\tmade from\tits mod\tits md5\n')
    for p,(d,src) in sorted(FILES.items()):
        assert open(NEW+p,'rb').read()==d,p; l='\t'.join([p,md(d),src,tsv.get(src,'?'),md(raw(src))])+'\n'; t.write(l)
        if p in ch: c.write(l); z.write(NEW+p,p)
print('models',len(on),'changed or new',len(ch),'new',len(on-was),'without a known mod',sum(s not in tsv for _,s in FILES.values()))
