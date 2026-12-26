"""Puts another gun's magazine body under a gun's own magazine nodes, so that the gun's own reload moves it."""
from magbuild import *
from aim import assemble
from nifmove import join,inv,own,places,verts,grow,bring,faces,EYE
def squeeze(n,i,w,mid,top,f,low):
    """narrows the part of a magazine that sits in the well to f, and eases back to its own width just below"""
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); step=(desc&0xF)*4; full=(desc>>54)&1; p+=18
    v=verts(n,i,w); k=1-(1-f)*np.clip((v[:,2]-(top-low))/1.5,0,1); v[:,0]=mid+(v[:,0]-mid)*k; r,t,s=w[i]; v=((v-t)/s)@r
    for j,x in enumerate(v): struct.pack_into('<3f' if full else '<3e',d,p+j*step,*x)
SKIP=re.compile('MagBullet|top casings|^bullets|InPrt')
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
