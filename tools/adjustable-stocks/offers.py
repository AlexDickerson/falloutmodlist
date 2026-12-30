"""No gun may offer a length mod apart from its stock: each new mod has its stock's keywords and slot, and the stock has a recipe."""
import json,struct,sys,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
import os
from pathlib import Path
d=json.load(open('survey/omods.json')); omod=d['omod']
recipe={c['target'] for c in d['cobj'].values()}
E='ready/Adjustable Stocks/IronManAdjStocks.esp'; ms=[m.lower() for m in header(E)[1]]
def key(f): i=f>>24; return f"{ms[i] if i<len(ms) else 'ironmanadjstocks.esp'}|{f&0xffffff:06x}"
new={}
for t,fid,fl,b in records(E,{'OMOD'}):
    x=dict(subs(b)); m=x.get('MNAM',b'')
    new[f'ironmanadjstocks.esp|{fid&0xffffff:06x}']=(key(struct.unpack_from('<I',x['DATA'],16)[0]),sorted(key(struct.unpack_from('<I',m,o)[0]) for o in range(0,len(m),4)))
bad=[];grouped=set();bases=set()
for g in json.load(open('lengths.json')):
    ext=[m['mod'] for m in g['mods'] if m['label']=='Extended'][0].lower(); bases.add(ext)
    if ext not in recipe: bad.append(('stock without recipe',ext))
    for m in g['mods']:
        k=m['mod'].lower(); grouped.add(k)
        if k==ext: continue
        if new[k]!=(omod[ext]['ap'],sorted(omod[ext]['mnam'])): bad.append(('slot or keywords differ',k,ext))
    grouped|={a.lower() for a in g.get('also',[])}
print('length mods not in any group',sorted(set(new)-grouped)); print('faults',bad)
# the Winchester M4A1's stocks
have=collections.Counter()
for k,v in omod.items():
    if 'mwiim4.esp|000002' in v['mnam'] and v['ap']=='mwiim4.esp|00003a':
        print(' M4 stock',k,v['name'],'GROUPED' if k in bases else '',v['model'].split('\\')[-1])
