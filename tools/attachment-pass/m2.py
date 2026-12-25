from m1 import *
def isauto(k):
    v=None
    for q in O[k]['pr']:
        if q[2]==25: v=q[3]
    return v
A={k for k in FW if isauto(k)}
if __name__=='__main__':
    print('auto',len(A),len(A&SF),'SF-A',len((SF&set(O))-A),'SF dead',len((SF&set(O))-set(FW)))
    for k in list((SF&set(O))-A)[:15]: print(O[k]['ed'],O[k]['full'],k in FW,[(q[2],q[1],q[3]) for q in O[k]['pr'] if q[2]==25],O[k]['inc'][:3])
    # per gun: slots holding auto parts, base flag
    c=Counter();S1=defaultdict(list)
    for w,(m,n) in MODE.items():
        if w not in GUNS: continue
        sl=tuple(sorted({(O[k]['apn'],cat(k)) for k in FIT[w] if isauto(k) }))
        base=bool(W[w]['flags']&0x8000)
        c[tuple(sorted(m)),len(sl),base]+=1
        S1[tuple(x[0] for x in sl)].append(n)
    for x in c.most_common():print(x)
    for s,v in sorted(S1.items(),key=lambda z:-len(z[1])): print(len(v),s,v[:3])
