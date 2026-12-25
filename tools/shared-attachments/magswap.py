"""Puts another gun's magazine body under a gun's own magazine nodes, so that the gun's own reload moves it."""
from magbuild import *
from aim import assemble
join=assemble.join; EYE=assemble.EYE
def inv(a): r=a[0].T; return r,-(r@a[1])/a[2],1/a[2]
def own(n,i):
    d=n.blk[i][1]; v=struct.unpack_from('<13f',d,n.av(i)+4); return np.array(v[3:12]).reshape(3,3),np.array(v[:3]),v[12]
def places(n):
    """world place of every node and shape, and each one's parent. The game drops the first node's own place"""
    w={0:EYE}; par={}; todo=[0]
    while todo:
        i=todo.pop()
        for c in n.kids(i):
            if c<0: continue
            t=n.blk[c][0]
            if 'TriShape' in t: w[c]=join(w[i],own(n,c)); par[c]=i
            elif t.endswith('Node'): w[c]=join(w[i],own(n,c)); par[c]=i; todo.append(c)
    return w,par
def verts(n,i,w):
    """the points of a shape in the model's space"""
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); step=(desc&0xF)*4; full=(desc>>54)&1; p+=18
    a=np.frombuffer(bytes(d[p:p+vs*step]),np.uint8).reshape(vs,step)[:,:12 if full else 6].copy(); v=a.view('<f4' if full else '<f2').reshape(vs,3).astype(float); g=w[i]
    return g[1]+g[2]*v@g[0].T
def grow(n,i,new):
    """adds children to a node"""
    d=n.blk[i][1]; p=n.av(i)+4+52+4; c,=struct.unpack_from('<I',d,p); struct.pack_into('<I',d,p,c+len(new)); q=p+4+4*c; n.blk[i][1]=d[:q]+struct.pack('<%di'%len(new),*new)+d[q:]
def bring(a,b,i,place):
    """copies shape i of b into a with its shader, at this place under its new parent. Returns the new block's number"""
    d=bytearray(b.blk[i][1]); assert struct.unpack_from('<I',d,4)[0]==0,'extra data'
    def s(x): return a.sid(b.str[x].decode('latin1')) if x>=0 else -1
    def add(t,x): a.blk.append([t,bytearray(x)]); return len(a.blk)-1
    struct.pack_into('<i',d,0,s(struct.unpack_from('<i',d,0)[0])); struct.pack_into('<i',d,8,-1); o=n_av=b.av(i)
    struct.pack_into('<13f',d,o+4,*place[1],*place[0].reshape(-1),place[2]); struct.pack_into('<i',d,o+4+52,-1)
    p=o+4+52+4+16; skin,sh,al=struct.unpack_from('<3i',d,p); assert skin<0
    t,x=b.blk[sh]; x=bytearray(x)
    if t=='BSLightingShaderProperty':
        ty,nm,ex,ct=struct.unpack_from('<4i',x); assert ex==0; tx,=struct.unpack_from('<i',x,40); rm,=struct.unpack_from('<i',x,60)
        struct.pack_into('<4i',x,0,ty,s(nm),0,-1); struct.pack_into('<i',x,40,add(*b.blk[tx])); struct.pack_into('<i',x,60,s(rm))
    else:
        assert t=='BSEffectShaderProperty'; nm,ex,ct=struct.unpack_from('<3i',x); assert ex==0; struct.pack_into('<3i',x,0,s(nm),0,-1)
    sh=add(t,x)
    if al>=0: y=bytearray(b.blk[al][1]); assert struct.unpack_from('<i',y,4)[0]==0; struct.pack_into('<i',y,0,s(struct.unpack_from('<i',y)[0])); struct.pack_into('<i',y,8,-1); al=add(b.blk[al][0],y)
    struct.pack_into('<3i',d,p,-1,sh,al); return add(b.blk[i][0],d)
def squeeze(n,i,w,mid,top,f,low):
    """narrows the part of a magazine that sits in the well to f, and eases back to its own width just below"""
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); step=(desc&0xF)*4; full=(desc>>54)&1; p+=18
    v=verts(n,i,w); k=1-(1-f)*np.clip((v[:,2]-(top-low))/1.5,0,1); v[:,0]=mid+(v[:,0]-mid)*k; r,t,s=w[i]; v=((v-t)/s)@r
    for j,x in enumerate(v): struct.pack_into('<3f' if full else '<3e',d,p+j*step,*x)
SKIP=re.compile('MagBullet|top casings|^bullets|InPrt')
def faces(n,i):
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); return np.frombuffer(bytes(d[p+18+vs*(desc&0xF)*4:][:tris*6]),'<u2').reshape(-1,3)
def neck(n,i,w):
    """the magazine cut 2, 2.75 and 3.5 below its top, where it sits in the well: x middle, back, front, top, width"""
    v=verts(n,i,w); t=v[faces(n,i)]; z=v[:,2].max(); out=[]
    for h in(2,2.75,3.5):
        c=z-h; q=[]
        for a,b in((0,1),(1,2),(2,0)):
            A,B=t[:,a],t[:,b]; k=(A[:,2]-c)*(B[:,2]-c)<0; f=((c-A[k,2])/(B[k,2]-A[k,2]))[:,None]; q.append(A[k]+f*(B[k]-A[k]))
        q=np.concatenate(q); assert len(q)>4,(n.name(i),h); out.append((q[:,0].min(),q[:,0].max(),q[:,1].min(),q[:,1].max()))
    o=np.median(out,0); return (o[0]+o[1])/2,o[2],o[3],z,o[1]-o[0]
def swap(host,donor):
    a=Nif(open(RAWS+host,'rb').read()); src=open(RAWS+donor,'rb').read(); b=Nif(src); wa,pa=places(a); wb,pb=places(b)
    old=[i for i in pa if 'TriShape' in a.blk[i][0] and BODY.match(a.name(i))]; assert old,(host,[a.name(i) for i in pa])
    new=[i for i in pb if 'TriShape' in b.blk[i][0] and not SKIP.search(b.name(i))]; assert new
    main=lambda n,l,w: max(l,key=lambda i: np.ptp(verts(n,i,w)[:,2])*len(verts(n,i,w))**.2)
    # an older and a newer magazine can hang on different nodes, each with its own body
    groups=defaultdict(list)
    for i in old: groups[pa[i]].append(i)
    bn=neck(b,main(b,new,wb),wb); info=[]
    done=set()
    for par,l in groups.items():
        m=main(a,l,wa); v=verts(a,m,wa)
        if np.ptp(v[:,2])<6: continue        # a strap or a window alone
        an=neck(a,m,wa); s=float(np.clip((an[2]-an[1])/(bn[2]-bn[1]),.92,1.05)); t=np.array([an[0]-s*bn[0],(an[1]+an[2])/2-s*(bn[1]+bn[2])/2,an[3]-s*bn[3]]); pl=(np.eye(3),t,s)
        f=an[4]/(s*bn[4]); b=Nif(src)
        if f<.97:
            for i in new: squeeze(b,i,wb,bn[0],bn[3],f,6.8 if 'ru556' in host else 5.5)      # the SR-556's well is the deepest
        kids=[bring(a,b,i,join(join(inv(wa[par]),pl),wb[i])) for i in new]; grow(a,par,kids); info.append((a.name(par),round(float((an[2]-an[1])/(bn[2]-bn[1])),3),[round(float(x),2) for x in t],round(float(an[4]/bn[4]),2)))
    for i in old:
        o=a.av(i); f,=struct.unpack_from('<I',a.blk[i][1],o); struct.pack_into('<I',a.blk[i][1],o,f|1)
    assert info; return a,info
# what goes where: donor index in GD by rounds
DON={30:['Magpul M3 30rnd PMAG','EMAG','Lancer','STANAG 30rnd','Daniel Defense','HK Gen II','HK STANAG Polymer','Troy'],40:['40rnd PMAG'],20:['PMAG 20 GEN']}
HAS={('aac_honeybadger.esp',30):'PMAG|EMAG|Colt',('aac_honeybadger.esp',40):'PMAG',('aac_honeybadger.esp',20):'PMAG',('ru556.esp',30):'PMAG|Colt',('ru556.esp',40):'PMAG',('ru556.esp',20):'PMAG',
('combinedarmsexpack.esp',30):'Colt',('mw1mike4.esp',30):'Colt'}
def todo():
    for (g,n),k in HOSTMAG.items():
        for d in DON[n]:
            dk,dm=next((x,m) for x,m in GD if d in O[x]['full'])
            if (g,n) in HAS and re.search(HAS[g,n],O[dk]['full']): 
                continue
            yield g,n,k,dk,dm
