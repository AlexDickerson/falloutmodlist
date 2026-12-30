from pathlib import Path
import hashlib,json,os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
E='ready/Adjustable Stocks/IronManAdjStocks.esp'; flags,ms=header(E)
d=json.load(open('survey/omods.json'))
keys={f"{k.split('|')[0].lower()}|{int(k.split('|')[1],16):06x}" for g in json.load(open('lengths.json')) for m in g['mods'] if m['label']=='Extended' for k in [m['mod']]}
src={d['omod'][k]['src'] for k in keys}|{c['src'] for c in d['cobj'].values() if c['target'] in keys}
low={f.lower():f for f in os.listdir(P)}
names=sorted({low[m.lower()] for m in set(ms)|src if m.lower() in low},key=str.lower)
with open('work/sources.tsv','w') as f:
    for n in names:
        data=open(os.path.join(P,n),'rb').read()
        f.write(f"{n}\t{len(data)}\t{hashlib.md5(data).hexdigest()}\t{'master' if n.lower() in [m.lower() for m in ms] else ''}\t{'winning record' if n in src else ''}\n")
counts={t:sum(1 for _ in records(E,{t})) for t in('OMOD','COBJ')}
print('flags',hex(flags),'masters',len(ms),ms,counts,'sources',len(names),'missing',[m for m in ms if m.lower() not in low and not m.lower().startswith(('fallout4','dlc'))])
order=[l.strip().lstrip('*') for l in open(P+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
pos={o.lower():i for i,o in enumerate(order)}
print('order',[(o,i) for i,o in enumerate(order) if o.lower().startswith('ironman')],len(order),'last master',max(ms,key=lambda m:pos.get(m.lower(),0)))
