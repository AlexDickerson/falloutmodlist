from pathlib import Path
"""For each stock group: the weapons in the load order that carry the keyword its mod attaches by."""
import json,os,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
files={f.lower():os.path.join(P,f) for f in os.listdir(P) if f.lower().endswith(('.esp','.esm','.esl'))}
order=[l.strip().lstrip('*') for l in open(P+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
active={l.strip()[1:].lower() for l in open(P+'/plugins.txt',encoding='utf-8-sig') if l.startswith('*')}
weap={};omod={};disp={o.lower():o for o in order}
for name in order:
    low=name.lower()
    if low not in files or (low not in active and not low.endswith('.esm')): continue
    ms=header(files[low])[1]
    def full(fid,ms=ms,name=name): i=fid>>24; return ((ms[i] if i<len(ms) else name).lower(),fid&0xffffff)
    for t,fid,fl,b in records(files[low],{'WEAP','OMOD'}):
        d=dict(subs(b)); ids=lambda tag:[full(struct.unpack_from('<I',d.get(tag,b''),o)[0]) for o in range(0,len(d.get(tag,b'')),4)]
        if t=='WEAP': weap[full(fid)]=(ids('KWDA'),d.get('EDID',b'').rstrip(b'\0').decode('latin1'),fl)
        else: omod[full(fid)]=ids('MNAM')
out=[]
for g in json.load(open('lengths.json')):
    ext=[m['mod'] for m in g['mods'] if m['label']=='Extended'][0]; pl,i=ext.split('|'); key=(pl.lower(),int(i,16))
    kw=set(omod[key]); guns=[k for k,v in weap.items() if kw&set(v[0])]
    guns.sort(key=lambda k:(k[0]!=key[0],any(s in weap[k][1].lower() for s in ('test','dummy','quest','unique','legend')),k[1]))
    out.append({**g,'guns':[[disp[k[0]],f'{k[1]:06X}',weap[k][1]] for k in guns[:6]]})
    print(g['name'],ext,len(guns),[w[2] for w in out[-1]['guns'][:3]])
json.dump(out,open('work/guns.json','w'),indent=1)
