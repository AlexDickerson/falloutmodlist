"""Writes shared_parts.json for the game check and series.json for the pictures."""
import re
import re,sys,json,pickle
from shareplug import *
solve_all(); REFS.add('fallout4.esm'); magmodels(); build()
CASE=lambda p: info[p][0]
KIND={'sight':'sight','muzzle':'muzzle','mag':'magazine'}

CASE=lambda k: [info[k[0]][0],'%06X'%k[1]]
new=[r for r in ROW if r[4] not in('already has it','left out: fixed flash hider')]; ids=list(OUT['OMOD'])      # one part per row, in the same order
assert len(new)==len(ids)
HOLD=defaultdict(list)
for r,me in zip(new,ids):
    f=first(OUT['OMOD'][me][2])['FULL']; f=f[:-1].decode('cp1252'); assert f==r[4],(f,r); HOLD[r[0],r[1]].append(dict(id='%06X'%(me[1]),name=f,kind=KIND[r[2]],donor=r[3]))
def first_part(w,ap,pt):
    """a workbench part of this gun whose model carries our points and that offers the slot"""
    pre={'p-scope':'P-IM_Rail','p-muzzle':'P-IM_Thread'}[pt]
    for m in sorted(SLOTMODELS[w[0],ap if pt=='p-scope' else 'muzzle'],key=lambda m:(len(m),m)):
        for k in FIT[w]:
            if O[k]['model'] and mp(O[k]['model'])==m and k in C and (pt!='p-scope' or ap_of(w[0],ap) in O[k]['slots'] or all(ap_of(w[0],ap) not in O[x]['slots'] for x in FIT[w])): return k
def gun(w,slots,key,name=None):
    ps=[]; need=[]
    for a in slots:
        ps+=HOLD[w[0],a]
        pt='p-scope' if a in[x[1] for x in RAIL] else 'p-muzzle' if 'Muzzle' in a else None
        k=pt and first_part(w,a,pt)
        if k and k not in need: need.append(k)
        elif pt and not k: print('no part to go first',w,a)
    return dict(key=key,name=name or W[w]['full'],plugin=info[w[0]][0],id='%06X'%w[1],first=[CASE(k) for k in need],firsts=[O[k]['full'] for k in need],parts=[{x:p[x] for x in('id','name','kind')} for p in ps])
slots=defaultdict(list)
for g,a in HOLD: slots[g].append(a)
G=[]
for g in slots:
    s=slots[g]; w=reps(g)[0]; key=re.sub(r'\W+','-',g.replace('.esp',''))
    if g=='wzxm4.esp':
        G+=[gun(w,[a for a in s if 'M16' not in a],'commando'),gun(reps(g)[1],[a for a in s if a!='ap_WZXM4_Scope'],'m16a2')]
    elif g=='mwiistango25.esp': G+=[gun(w,[a for a in s if 'ScopeI' not in a],key),gun(w,[a for a in s if 'ScopeI' in a],key+'-raised',W[w]['full']+' with the raised guard')]
    else: G.append(gun(w,s,key))
HERE='/root/falloutmodlist/tools/'
for g in G: print(g['key'],g['name'],g['plugin'],g['id'],g['firsts'],Counter(p['kind'] for p in g['parts']))
SHOW=['UH-1','C-More','Romeo 8T','HE510C','Kobra','HAMR','ACOG','SRO','Kazan']; MUZ=['Hybrid','RC2','Ultra','SOCOM','762','Saker']
series=[]
for i,g in enumerate(G):
    si=[p for p in g['parts'] if p['kind']=='sight']; mu=[p for p in g['parts'] if p['kind']=='muzzle']; ma=[p for p in g['parts'] if p['kind']=='magazine']
    pick=lambda l,n: next((p for p in l if re.search(n,p['name'])),None)
    refl=[p for p in(pick(si,SHOW[(i+j)%len(SHOW)]) for j in range(len(SHOW))) if p]
    msbs=[p for p in refl if re.search('Kobra|HE510C',p['name'])][:1]; big=[p for p in refl if re.search('HAMR|ACOG',p['name'])][:1]; other=[p for p in refl if p not in msbs+big][:1]
    sup=[p for p in(pick(mu,MUZ[(i+j)%len(MUZ)]) for j in range(len(MUZ))) if p]
    for j,s in enumerate(msbs+big+other or [None]):
        ps=[*g['first'],*([['IronManSharedParts.esp',s['id']]] if s else []),*([['IronManSharedParts.esp',sup[j%len(sup)]['id']]] if sup else []),*([['IronManSharedParts.esp',ma[j%len(ma)]['id']]] if ma else [])]
        series.append(dict(item='shared-'+g['key'],subject=' '.join(re.sub(r'^\[.*?\] ','',x['name']) for x in([s] if s else [])+([sup[j%len(sup)]] if sup else [])+([ma[j%len(ma)]] if ma else [])),gun=[g['plugin'],g['id']],parts=ps,poses=['hip','aimed'] if j==0 else ['aimed']))
json.dump([{k:v for k,v in g.items() if k!='firsts'} for g in G],open(HERE+'game-checks/extra/shared_parts.json','w'),indent=1)
json.dump(series,open('series.json','w'),indent=1); print(len(series)); print(series[0]); print(series[-1])
