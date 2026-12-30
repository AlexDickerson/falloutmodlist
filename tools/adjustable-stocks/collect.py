"""Gathers every stock model already extracted in Stream Work into survey/models, one copy per content, with its sources."""
import zipfile,glob,re,os,hashlib,json
from pathlib import Path
SW=Path('..'); OUT=Path('survey/models'); OUT.mkdir(parents=True,exist_ok=True)
want=lambda name: re.search(r'stock[^/\\]*\.nif$',name,re.I) and not re.search(r'stockade|stockless|setdressing|casing|ammo/',name,re.I)
def rel(p):
    p=p.replace('\\','/'); i=p.lower().rfind('meshes/'); return p[i:].lower() if i>=0 else p.split('/')[-1].lower()
found={}
def add(data,path,source):
    r=rel(path); h=hashlib.md5(data).hexdigest()
    e=found.setdefault((r,h),{'path':r,'md5':h,'sources':[]})
    e['sources'].append(source); e['data']=data
for z in sorted(glob.glob('../Shared Attachments/results*/*.zip')):
    Z=zipfile.ZipFile(z)
    for n in Z.namelist():
        if want(n) and '..' not in n: add(Z.read(n),n,z.replace('\\','/')[3:])
for base,dirs,files in os.walk(SW):
    b=base.replace('\\','/')
    if 'adjustable-stocks' in b or re.search(r'/(ready|prepared)[^/]*(/|$)|round [^/]* files',b,re.I): continue   # our own built copies
    for f in files:
        p=b+'/'+f
        if f.lower().endswith('.nif') and want(p[3:]): add(open(p,'rb').read(),p,p[3:])
rows=sorted(found.values(),key=lambda e:(e['path'],e['md5']))
for n,e in enumerate(rows):
    e['id']=n; (OUT/f'{n:03d}.nif').write_bytes(e.pop('data'))
Path('survey/models.json').write_text(json.dumps(rows,indent=1))
print(len(rows))
