import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from verify import *
# 1. a part that keeps its model must keep its own aiming data, camera offsets and animation keywords
def V(k,pr,res):
    c=Counter()
    for q in pr:
        i=pid(q)
        if i in VIS: c[i,res(struct.unpack_from('<I',q,12)[0]) if q[0] in(4,6) else q[12:20]]+=1
        elif i==31:
            x=res(struct.unpack_from('<I',q,12)[0]);n=kw(x)
            if n.lower().startswith(('anims','g11_anims')) and 'obsolete' not in n.lower(): c[i,n]+=1
    return c
n=0
for k in P:
    if k not in O: continue
    a=V(k,O[k]['r']['pr'],lambda v:key(O[k]['p'],v));b=V(k,P[k][1],rk)
    if a!=b: n+=1;print('AIM/ANIM',O[k]['ed'],'lost',list((a-b))[:3],'gain',list((b-a))[:3])
print('aiming or animation differs:',n)
# 2. no special keywords gained
for k in P:
    if k not in O: continue
    f=lambda pr,res:{kw(res(struct.unpack_from('<I',q,12)[0])) for q in pr if pid(q)==31}
    g=[x for x in f(P[k][1],rk)-f(O[k]['r']['pr'],lambda v:key(O[k]['p'],v)) if any(z in x.lower() for z in SPECIALKW)]
    if g: print('SPECIAL',O[k]['ed'],g)
print('misspelled',[P[k][0] for k in P if 'eciever' in P[k][0]])
for w in GUNS:
    if W[w]['full'] in('Makarov PM','Mk 12','AI AX50','Mossberg 500','AEK-973','IF54','TNP-45 Submachine Gun','American 180'):
        print(W[w]['full'],W[w]['ed'],[(O[k]['ed'] if k in O else 'NEW',live(k)[0]) for k in set(FIT[w])|newfit[w] if crec[k] and (k not in O or cat(k)=='receiver')],'default',[(O[k]['ed'],live(k)[0]) for b in W[w]['ob'] if b['default'] for k in expand(b['inc']) if k in O and cat(k)=='receiver'])
