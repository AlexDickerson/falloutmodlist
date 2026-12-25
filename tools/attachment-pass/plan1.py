from m2 import *
AUTOKW=('fallout4.esm',0x0A191C)
def pk(k,i): return key(O[k]['p'],i)
def ammo_of(k):
    a=None
    for q in O[k]['pr']:
        if q[2]==61 and q[3]: a=pk(k,q[3])
    return a
def wammo(w):
    p,raw,dd,f=db['WEAP'][w][-1];return key(p,struct.unpack_from('<I',first(dd)['DNAM'],0)[0])
def expand(ks,seen=()):
    r=[]
    for k in ks:
        if k in O and k not in seen: r+= [k]+expand(O[k]['inc'],seen+(k,))
    return r
def builds(w):
    return [(o['default'],o['inc'],o['full'],o['kws']) for o in W[w]['ob']]
def native(w):
    B=[b for b in builds(w) if b[0]] or builds(w)[:1]
    s=Counter()
    for b in B:
        a=wammo(w)
        for k in b[1]:
            if k in O and ammo_of(k): a=ammo_of(k)
        s[a]+=1
    return s.most_common(1)[0][0] if s else wammo(w)
NAT={w:native(w) for w in GUNS}
# the ammo fix (Alex: real calibers) settled these on the gun's own round; their stock builds used a conversion receiver
for w in GUNS:
    if W[w]['ed'] in('skb_IF54','skb_TNP45'): NAT[w]=wammo(w)
CONV={k for k in FW if ammo_of(k) and not any(NAT[w]==ammo_of(k) for w in FW[k])}
MIX={k for k in FW if ammo_of(k) and k not in CONV and any(NAT[w]!=ammo_of(k) for w in FW[k])}
an=lambda a: ed('AMMO',a)
if __name__=='__main__':
    print('conversions',len(CONV),'craft',sum(bool(C[k]) for k in CONV),Counter(cat(k) for k in CONV),Counter(O[k]['apn'] for k in CONV).most_common(25))
    print('mixed',len(MIX))
    for k in MIX: print('  MIX',O[k]['full'],an(ammo_of(k)),[(W[w]['ed'],an(NAT[w])) for w in FW[k]][:5])
    print('--- builds using a conversion')
    n=0
    for w in sorted(GUNS,key=lambda w:W[w]['ed']):
        for d,inc,full,kws in builds(w):
            for k in expand(inc):
                if k in CONV or (ammo_of(k) and ammo_of(k)!=NAT[w]): n+=1;print(W[w]['ed'],'|',W[w]['full'],'default' if d else 'spawn',[kw(x) for x in kws][:4],'|',O[k]['apn'],O[k]['full'],an(ammo_of(k)),'native',an(NAT[w]), 'direct' if k in inc else 'collection')
    print(n)
