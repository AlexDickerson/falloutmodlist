"""The M16 pattern receivers of wzxm4.esp get a flat top: the carry handle moves into the Ironsights part, so any optic takes its
place. No triangle is cut. The ones of the handle are emptied in the receiver and the others in the handle."""
import re,struct
from nifmove import *
B='meshes/warfightersworkshop/wzxm4/'; HANDLE='meshes/ironman/shared/wzxm4/m16handle.nif'
UP=.5              # the rail stands a little higher than the M4's, so that most optics look over the front sight
RAILTOP=6.7+UP; OLD=3.37
# receiver: the shape with the handle, the shapes of its rear sight
MAIN={'bodym16.nif':(r'.*Mesh\.002_SEModelMesh\.002$',r'.*Mesh\.(016|115)_SE'),**{f:(r'.*LOD0_SEModelMesh_SEModelMesh$',r'.*Mesh\.057_SE') for f in('bodym16a1.nif','bodycar15.nif','bodym16k.nif')}}
def empty(n,i,gone):
    """these triangles shrink to a point, so counts and segments stay as they are"""
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); q=p+18+vs*(desc&0xF)*4; assert len(gone)==tris
    for t in np.nonzero(gone)[0]: struct.pack_into('<3H',d,q+6*int(t),0,0,0)
def handle(n,i,w):
    """triangles of the handle: linked to a point over the deck"""
    v=verts(n,i,w); f=faces(n,i); return (v[f][:,:,2].max(1)>6.78)&(v[f][:,:,1].min(1)>-2.0)
def shape(n,rx,ws): return [i for i in ws if 'TriShape' in n.blk[i][0] and re.match(rx,n.name(i))]
def setpoint(n,name,t):
    for i in n.find('BSConnectPoint::Parents'):
        d=n.blk[i][1]; c,=struct.unpack_from('<I',d,4); p=8
        for _ in range(c):
            w=[]
            for _ in range(2): l,=struct.unpack_from('<I',d,p); w.append(bytes(d[p+4:p+4+l]).decode()); p+=4+l
            if w[1]==name: struct.pack_into('<3f',d,p+16,*t); return
            p+=32
    raise KeyError(name)
def flat(m,data,m4):
    n=Nif(data); f=m.split('/')[-1]; ws,_=places(n); i,=shape(n,MAIN[f][0],ws); g=handle(n,i,ws); empty(n,i,g); rs=re.compile(MAIN[f][1]); h=n.hide(lambda s: bool(rs.match(s))); assert h
    b=Nif(m4); wb,_=places(b); j,=shape(b,r'XM4_merged_SEModelMesh\.002_',wb); v=verts(b,j,wb); q=v[faces(b,j)]; empty(b,j,~((q[:,:,2].min(1)>5.7)&(q[:,:,1].max(1)<12.2)))
    grow(n,0,[bring(n,b,j,join((np.eye(3),np.array([0,0,UP]),1.),wb[j]))]); setpoint(n,'P-Scope',(0,0,UP)); print(f,'handle triangles',int(g.sum()),'of',len(g),h); return n
def carry(data,base_):
    """the handle with its rear sight, as the Ironsights part"""
    a=Nif(base_); a.hide(lambda s: True); b=Nif(data); wb,_=places(b); l=shape(b,MAIN['bodym16.nif'][0],wb); empty(b,l[0],~handle(b,l[0],wb)); l+=shape(b,MAIN['bodym16.nif'][1],wb)
    grow(a,0,[bring(a,b,j,join((np.eye(3),np.array([0,0,-UP]),1.),wb[j])) for j in l]); a.set_child('C-Scope'); return a
