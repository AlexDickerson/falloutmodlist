"""Reads the meshes the game would load from the server's copy of the installed list (read only): argv[1] is a list of model paths."""
import io,json,subprocess,sys,tarfile
from pathlib import Path
HERE=Path.cwd()
ssh=json.loads((HERE.parent/'_slots/game/config.json').read_text())['server']
want=[l.strip().lower() for l in open(sys.argv[1]) if l.strip()]
remote=r'''
import io,os,sys,tarfile,json
want=set(json.load(sys.stdin)); root=os.path.join(sys.argv[1],'base')
found={}
for a,dirs,files in os.walk(root,followlinks=True):
    for f in files:
        p=os.path.join(a,f); r=os.path.relpath(p,root).replace(os.sep,'/').lower()
        i=r.find('meshes/')
        if i>=0 and r[i+7:] in want: found[r[i+7:]]=p
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as t:
    for k,p in sorted(found.items()):
        data=open(p,'rb').read(); ti=tarfile.TarInfo(k); ti.size=len(data); t.addfile(ti,io.BytesIO(data))
'''
import shlex
r=subprocess.run([*ssh['ssh'],f"python3 -c {shlex.quote(remote)} {shlex.quote(ssh['folder'])}"],input=json.dumps(want).encode(),capture_output=True,timeout=600)
if r.returncode: sys.exit('remote failed: '+r.stderr.decode(errors='replace')[-600:])
out=HERE/'server-meshes'; n=0
for m in tarfile.open(fileobj=io.BytesIO(r.stdout)):
    if '..' in m.name or m.name.startswith('/') or ':' in m.name or not m.isfile(): continue
    p=out/m.name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(tarfile.open(fileobj=io.BytesIO(r.stdout)).extractfile(m.name).read()); n+=1
print('asked',len(want),'got',n)
