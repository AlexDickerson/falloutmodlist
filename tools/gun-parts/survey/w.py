from v import *
kn=lambda a:K.get(a,str(a))
ismz=lambda m:bool(re.search('muzzle|brake|suppress|silenc|flash',(kn(M[m]['ap'])+' '+M[m]['ed']),re.I)) and not re.search('barrel|receiver',kn(M[m]['ap']),re.I)
isbar=lambda m:bool(re.search('barrel',kn(M[m]['ap']),re.I)) and not re.search('under',kn(M[m]['ap'])+M[m]['ed'],re.I)
def chamber(b,p):
    c=[x.points[:,1].max() for x in b[0] if not x.effect and re.search('cylinder(?!stop|rel)|^CYL|^Chamber',x.name,re.I) and 2<np.ptp(x.points[:,1])<12]
    if c: return np.array([0,min(c),0])
    if any('Cylinder' in x.name for x in b[0]): return np.array([0,4.8,0])   # T6M .357: frame named, cylinder not
    q=[v for l,v in p['p-barrel'] if v[1]>.5]
    return q[-1] if q else None
def length(k,parts):
    r=points(k,parts)
    if not r[0]: return None
    b,p=r
    pr=[(l,v) for l,v in p['p-projectilenode'] if l=='base' or not ismz(l)]
    axis=(pr or p['p-projectilenode'] or p['p-muzzle'] or [(0,None)])[-1][1]
    cas=p['p-casing'][-1][1] if p['p-casing'] else chamber(b,p)
    if axis is None: return None
    ends=[];how=[]
    if pr: ends.append(max(v[1] for l,v in pr)); how.append('node')
    mz=[v[1] for l,v in p['p-muzzle'] if abs(v[2]-axis[2])<1.2 and abs(v[0]-axis[0])<1.2]
    if not pr and mz: ends.append(max(mz)); how.append('muzzle')
    if not ends:   # solid geometry round the bore, muzzle device left out
        for s in b[0]:
            if s.effect or s.part!='base' and ismz(s.part): continue
            q=s.points[(np.hypot(s.points[:,0]-axis[0],s.points[:,2]-axis[2])<.75)]
            if len(q): ends.append(q[:,1].max())
        how=['mesh']
    if not ends: return None
    e=max(ends)
    if cas is None: return None,how[0],e
    return (e-cas[1])*1.43,how[0],e
if __name__=='__main__':
    exec(open('u.py').read().split('e=[]')[0].split('\n',2)[2])
    L={}
    for k in G:
        try: L[k]=length(k,default(k))
        except Exception as ex: L[k]=None; print('ERR',G[k][0],k,repr(ex)[:80])
    pickle.dump(L,open('L.pkl','wb'))
    r=[]
    for k,v in sorted(L.items(),key=lambda t:G[t[0]][0]):
        if v and v[0] and G[k][0] in real: r.append(v[0]/real[G[k][0]]); print('%-20s %-24s real %5.1f got %5.1f %s'%(G[k][0],k[0][:24],real[G[k][0]],v[0],v[1]))
    r=np.array(r);print(len(r),np.percentile(r,[10,25,50,75,90]).round(2),(abs(r-1)<.2).mean())
    print('none',sum(v is None for v in L.values()),'nocasing',sum(v is not None and v[0] is None for v in L.values()),'ok',sum(bool(v and v[0]) for v in L.values()))
    print('odd',[(G[k][0],k[0],round(v[0],1),v[1]) for k,v in L.items() if v and v[0] is not None and v[0]<5])
    # barrel parts
    have=lambda m:nm(M[m]['model'])+'.pickle' in models.where
    bars=collections.defaultdict(list)
    for k in G:
        for m in {*G[k][1],*G[k][2]}:
            if m in M and isbar(m): bars[k].append(m)
    al={m for v in bars.values() for m in v}
    print('barrel parts',len(al),'with a model',sum(bool(M[m]['model']) for m in al),'model on hand',sum(bool(M[m]['model']) and have(m) for m in al),'guns',len(bars),'pairs',sum(map(len,bars.values())))
    print('to fetch',len({nm(M[m]['model']) for m in al if M[m]['model'] and not have(m)}))
    print(collections.Counter(kn(M[m]['ap']) for m in al).most_common(30))
