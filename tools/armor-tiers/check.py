"""Compare IronManArmorTiers.esp with the records it overrides, then add up what enemies wear.

usage: PLUGINS=<folder> python3 check.py <output folder>
"""
import itertools
import sys
from data import *
import rules, data

out=esp.Plugin(os.path.join(sys.argv[1],'IronManArmorTiers.esp'),'ironmanarmortiers.esp')
assert out.light and not out.localized and len(out.masters)<255
assert [order[m] for m in out.masters]==sorted(order[m] for m in out.masters)
def norm(sig,s,x,p):
    """Field with every form ID replaced by its owner, so two plugins can be compared."""
    from formids import forms
    x=bytearray(x); ids=[]
    for o in forms(sig,s,bytes(x)):
        f=u32(x,o); ids.append(p.key(f) if f not in(0,0xFFFFFFFF) else f); x[o:o+4]=b'\0'*4
    return bytes(x),ids
diff=collections.Counter(); new={}
for sig,form,flags,at,size in out.records(('ARMO','OMOD')):
    k=out.key(form); assert k[0]!=out.name and rec[k][0]==sig
    a=S(k); b=list(esp.subs(out.data(flags,at,size))); p=pl(k)
    assert [s for s,_ in a]==[s for s,_ in b],k
    for (s,x),(_,y) in zip(a,b):
        if s in('FULL','DESC') and p.localized:
            text=y.rstrip(b'\0').decode('cp1252'); assert s=='DESC' or not u32(x) or text==p.text(x),(k,text); continue
        nx,ix=norm(sig,s,x,p); ny,iy=norm(sig,s,y,out)
        assert ix==iy,(k,s)
        if nx!=ny: assert len(nx)==len(ny); diff[sig,s]+=1; assert (sig,s) in {('ARMO','FNAM'),('ARMO','BOD2'),('ARMO','OBTS'),('OMOD','DATA')},(k,s)
    new[k]=b
print('fields that differ:',dict(diff))
# from here on, read ratings from the new plugin
for k,b in new.items():
    data._c[k]=b; s,p,fl,o,z=rec[k]; rec[k]=(s,out,fl,o,z)
PART={'torso':{33,36,41,54,55,56,57,58},'head':{30,31,32,46,47,48,49,50,52},'left arm':{33,34,37,42},'right arm':{33,35,38,43},
      'left leg':{33,39,44},'right leg':{33,40,45}}
def choices(k,seen=()):
    if k not in rec or k in seen: return set()
    if rec[k][0]=='ARMO': return {k}
    if rec[k][0]!='LVLI': return set()
    r=set()
    for v in G(k,'LVLO'): r|=choices(pl(k).key(u32(v,4)),seen+(k,))
    return r
values=collections.Counter(); odd=collections.Counter()
for k in by['ARMO']:
    if k[0] not in rules.OURS and set(keys(k,'RNAM'))&rules.HUM: values[round(rules.default(k))]+=1
print('default ratings:',dict(values))
for o in by['OTFT']:
    its=[choices(i) for i in keys(o,'INAM')]
    for part,where in PART.items():
        per=[]                      # best rated choice per entry, entries sharing a slot can't stack
        for c in its:
            best=max(((rules.default(x),x) for x in c if slots(x)&where),default=None)
            if best and best[0]>0: per.append(best)
        per.sort(reverse=True); worn=[]
        for r,x in per:
            if not any(slots(x)&slots(y) for _,y in worn): worn.append((r,x))
        t=round(sum(r for r,_ in worn))
        if t not in(0,10,20,30,40,50,100): odd[t,' + '.join('%s %g'%(full(x),r) for r,x in worn)]+=1
for (t,n),c in sorted(odd.items(),reverse=True): print(t,n,f'({c})')
