from pathlib import Path
import json,sys,struct,glob,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
bases={m['mod'].lower() for g in json.load(open('lengths.json')) for m in g['mods'] if m['label']=='Extended'}
bases={f"{k.split('|')[0]}|{int(k.split('|')[1],16):06x}" for k in bases}
for p in sorted(glob.glob('work/server-plugins/*')):
    name=os.path.basename(p); ms=header(p)[1]; n=0; hits=[]
    def full(f): i=f>>24; return f"{(ms[i] if i<len(ms) else name).lower()}|{f&0xffffff:06x}"
    for t,fid,fl,b in records(p,{'OMOD','COBJ'}):
        d=dict(subs(b)); k=full(fid)
        if t=='OMOD':
            n+=1
            if k in bases or b'stock' in d.get('MODL',b'').lower(): hits.append((k,d.get('MODL',b'')[:80]))
        elif 'CNAM' in d and full(struct.unpack('<I',d['CNAM'])[0]) in bases: hits.append(('recipe of',full(struct.unpack('<I',d['CNAM'])[0])))
    print(name,'omods',n,hits[:6],len(hits))
