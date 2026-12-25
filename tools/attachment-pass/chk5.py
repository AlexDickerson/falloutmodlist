import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from verify import *
def val(pr,i):
    r=[q[12:16] for q in pr if pid(q)==i];return r[-1] if r else None
c=Counter();out=defaultdict(list)
for k in P:
    if k not in O: continue
    us=[w for w in used[k]]
    if not us: continue
    old=O[k]['r']['pr'];n=P[k][1]
    if (au(old)==1)!=(au(n)==1): out['auto changed in a build'].append((O[k]['ed'],W[us[0]]['ed'],au(old),au(n)))
    a=val(old,61);b_=val(n,61)
    ka=key(O[k]['p'],struct.unpack('<I',a)[0]) if a else None;kb=rk(struct.unpack('<I',b_)[0]) if b_ else None
    if ka!=kb: out['ammo changed in a build'].append((O[k]['ed'],[W[u]['ed'] for u in us][:3],ed('AMMO',ka) if ka else None,ed('AMMO',kb) if kb else None))
for a,v in out.items():print(len(v),a);[print('  ',x) for x in v[:30]]
# extra slots and models kept
print('lists touched',[(ed('LVLI',k)) for (t,k) in recs if t=='LVLI'])
print('misc names',[ [x[:-1].decode() for a,x in sb(d) if a==b'FULL'][0] for (t,k),(f,d) in list(recs.items()) if t=='MISC'][::9])

# effective round of every build, before and after
def eff(w,inc,after):
    a=wammo(w)
    for k in inc:
        if k not in O: continue
        pr=P[k][1] if after and k in P else O[k]['r']['pr'];v=val(pr,61)
        if v: a=(rk if after and k in P else (lambda z:key(O[k]['p'],z)))(struct.unpack('<I',v)[0])
    return a
for w in GUNS:
    for b in W[w]['ob']:
        x,y=eff(w,b['inc'],0),eff(w,b['inc'],1)
        if x!=y: print('ROUND',W[w]['full'],W[w]['ed'],'default' if b['default'] else 'spawn',b['full'],ed('AMMO',x),'->',ed('AMMO',y))
def m_(k,after):
    pr=P[k][1] if after and k in P else O[k]['r']['pr'];return au(pr)
rows=[]
for w in GUNS:
    if uniq(w): continue
    bef={'auto' if m_(k,0)==1 else 'semi' for k in FIT[w] if C[k] and cat(k)=='receiver'}
    aft={live(k)[0] for k in set(FIT[w])|newfit[w] if crec[k] and live(k)[0] in modeof}
    if 'auto' in bef and not aft and want(w)=={'semi'}: rows.append(W[w]['full']+(' (automatic!)' if baseauto(w) else ''))
print('LOST AUTO',len(rows),sorted(rows))
