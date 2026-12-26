"""Reads the finished plugin and models back on their own and checks them."""
from offs import *
import shareplug; shareplug.solve_all(); shareplug.magmodels()
import struct
from omod import parse
b=open('/tmp/mod/IronManSharedParts.esp','rb').read(); n,=struct.unpack_from('<I',b,4); h=list(subs(b[24:24+n])); mast=[x[:-1].decode('cp1252').lower() for t,x in h if t==b'MAST']; ME='ironmansharedparts.esp'
print('flags',hex(struct.unpack_from('<I',b,8)[0]),'masters',len(mast),'in load order',[res.index(m) for m in mast]==sorted(res.index(m) for m in mast))
rk=lambda v:((mast+[ME])[v>>24],v&0xffffff); R={}; i=24+n; order=[]
while i<len(b):
    assert b[i:i+4]==b'GRUP'; e=i+struct.unpack_from('<I',b,i+4)[0]; i+=24
    while i<e: t=b[i:i+4].decode(); l,f,fid=struct.unpack_from('<III',b,i+4); k=rk(fid); assert k not in R and (k[0]==ME and 0x800<=k[1]<=0xfff or t=='OMOD' and k in O and O[k]['apn']=='ap_M16_WZXM4_Scope'),k; R[k]=(t,b[i+24:i+24+l]); i+=24+l
    assert i==e
known={k for t in db for k in db[t]}|set(R); bad=[]; ref=lambda v,w: (v==0 or rk(v) in known) or bad.append((w,rk(v)))
XP={}
for k,(t,d) in R.items():
    s=list(subs(d)); f=dict(s)
    if t=='OMOD':
        D=f[b'DATA']; ni,np_=struct.unpack_from('<II',D); ap,ns=struct.unpack_from('<II',D,16); o=24+4*ns; nk,=struct.unpack_from('<I',D,o); o+=4+8*nk; assert ni==0 and ns==0 and len(D)==o+24*np_
        q=[D[o+24*j:o+24*j+24] for j in range(np_)]
        for x in q:
            if x[0] in(4,6): ref(struct.unpack_from('<I',x,12)[0],'prop')
        ref(ap,'ap'); ref(struct.unpack('<I',f[b'MNAM'])[0],'mnam')
        if b'LNAM' in f: ref(struct.unpack('<I',f[b'LNAM'])[0],'lnam')
        m='meshes/'+f[b'MODL'][:-1].decode().replace('\\','/').lower(); assert m in FILES or os.path.exists(RAW+m),m
        XP[k]=(f[b'FULL'][:-1].decode(),rk(ap),rk(struct.unpack('<I',f[b'MNAM'])[0]),m,q,f[b'EDID'])
    else: ref(struct.unpack('<I',f[b'CNAM'])[0],'cnam'); c=rk(struct.unpack('<I',f[b'CNAM'])[0]); assert c in db['OMOD'] or R[c][0]=='OMOD'
print('dangling',bad,Counter(t for t,_ in R.values()),'same editor names',[x for x,c in Counter(v[5] for v in XP.values()).items() if c>1])
# every shared part on every gun it fits, with every receiver: it finds its place and the reticle is on the line
worst=[];cnt=Counter()
rails={ap_:(g,a) for (g,a) in RAIL for ap_ in {O[k]['ap'] for w in reps(g) for k in FIT[w] if O[k]['apn']==a}}
for k,(full,ap,ma,m,q,ed_) in XP.items():
    g=ma[0]; ws=[w for w in HOSTS if ma in W[w]['kw'] and w[0]==ma[0]]; assert ws,full
    n_=Nif(FILES[m][0] if m in FILES else raw(m)); 
    for w in ws:
        kind='sight' if '/ironman/shared/' in m and any(p for p in [mo_ for mo_ in [n_.blk[n_.find('BSConnectPoint::Children')[0]][1]]] if b'C-IM_Rail' in p) else 'other'
        if kind=='sight':
            slot=next(a for (x,a) in RAIL if x==ma[0] and ap in {O[z]['ap'] for z in FIT[w] if O[z]['apn']==a} ) 
            parts=hostbuild(w,slot)
        else: parts=[p for p in default(w) if O[p]['ap']!=ap]
        bl=put_(w,parts,m) if m in FILES else aim.assemble.build(models_(),base(w),[(p,mp(O[p]['model'])) for p in parts if O[p]['model']]+[('X',m)])
        cnt[kind,'X' in bl[3]]+=1
        if kind!='sight': continue
        fov,off,at,_=zoom(w,parts); f=lambda x:struct.unpack_from('<f',x,12)[0]; pid=lambda x:struct.unpack_from('<H',x,8)[0]
        for x in q:
            if pid(x)==67: off=np.array(Zb[rk(struct.unpack_from('<I',x,12)[0])][1][3:],float)
        for x in q:
            if pid(x) in(70,71,72): assert x[4]==2; off[pid(x)-70]+=f(x)
            if pid(x)==49: assert x[4]==0; fov=f(x)
        c,_=center(bl[0],'X'); s=stand(w,parts,'sighted'); v=s[0]@c+s[1]-off; worst.append((max(abs(v[0]),abs(v[2]-.03))/v[1]*100,full,W[w]['full'],w[0],np.round(v,2).tolist(),round(fov,2)))
print(cnt); worst.sort(reverse=True); print('sights',len(worst),'worst, percent of distance',[(round(x[0],2),*x[1:]) for x in worst[:4]])
