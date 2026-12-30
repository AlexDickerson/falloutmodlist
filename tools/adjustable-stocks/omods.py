"""Which weapon mods in the load order use the surveyed stock models."""
import json,sys,os,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
rows={r['id']:r for r in json.load(open('survey/models.json'))}
S=[7,17,38,44,55,58,70,73,90,94,99,124,128,129,154,156,162,164,167,168,171,178,185,186,187,205,213,215,217,222,233,235]
D={6:7,34:44,78:77,100:99,133:136,134:136,135:136,155:154,157:156,159:158,163:162,165:164,169:167,170:168,179:177,206:205,209:208,216:215,218:217,223:222,226:225,234:233,236:235}
def tail(p):
    p=p.lower().replace('\\','/'); return p.split('meshes/',1)[-1]
names={}
for i in S+[d for d,o in D.items() if o in S]:
    names[i]=tail(rows[i]['path'])
files={f.lower():os.path.join(P,f) for f in os.listdir(P) if f.lower().endswith(('.esp','.esm','.esl'))}
order=[l.strip().lstrip('*') for l in open(P+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
active={l.strip()[1:].lower() for l in open(P+'/plugins.txt',encoding='utf-8-sig') if l.startswith('*')}
omod={};cobj={};missing=[]
for name in order:
    low=name.lower()
    if low.startswith(('fallout4','dlc','cc')) and low not in files: continue
    if low not in files: missing.append(name); continue
    if low not in active and not low.endswith('.esm'): continue
    ms=header(files[low])[1]
    def key(fid): i=fid>>24; return ((ms[i] if i<len(ms) else name).lower(),fid&0xffffff)
    for t,fid,fl,b in records(files[low],{'OMOD','COBJ'}):
        s=list(subs(b)); d=dict(s)
        if t=='OMOD': omod[key(fid)]=(name,d.get('MODL',b'').rstrip(b'\0').decode('latin1'),d.get('FULL',b'').rstrip(b'\0').decode('cp1252'),fl)
        elif 'CNAM' in d: cobj[key(fid)]=(name,key(struct.unpack('<I',d['CNAM'])[0]))
def mpath(m): m=m.lower().replace('\\','/'); return m[7:] if m.startswith('meshes/') else m
use={}
for i,p in names.items():
    base=p.split('/')[-1]
    exact=[k for k,v in omod.items() if v[1] and (mpath(v[1])==p or ('/' not in p and mpath(v[1]).split('/')[-1]==p))]
    use[i]=exact
    print(i,p[-70:],'->',[(k[0],hex(k[1]),omod[k][2]) for k in exact][:6],len(exact))
print('missing plugins',len(missing),missing[:5])
json.dump({str(i):[[k[0],k[1],omod[k][0],omod[k][1],omod[k][2]] for k in v] for i,v in use.items()},open('work/use.json','w'),indent=1)

print('--- search')
for k,v in omod.items():
    m=v[1].lower()
    if any(s in m for s in ('stock_adsmove','stock_mix1','bo24coslo','mwimike4','wzxm4','ru556_stock_fab','ru556_stock_viper')) and 'stock' in m: print(k[0],hex(k[1]),v[1],'|',v[2],'|',v[0])
