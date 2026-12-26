"""Moves shapes from one model into another, and finds where nodes and shapes sit."""
import struct
import numpy as np
from aim import assemble
from nifio import Nif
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
        struct.pack_into('<4i',x,0,ty,s(nm),0,-1); struct.pack_into('<i',x,40,add(*b.blk[tx]) if tx>=0 else -1); struct.pack_into('<i',x,60,s(rm))
    else:
        assert t=='BSEffectShaderProperty'; nm,ex,ct=struct.unpack_from('<3i',x); assert ex==0; struct.pack_into('<3i',x,0,s(nm),0,-1)
    sh=add(t,x)
    if al>=0: y=bytearray(b.blk[al][1]); assert struct.unpack_from('<i',y,4)[0]==0; struct.pack_into('<i',y,0,s(struct.unpack_from('<i',y)[0])); struct.pack_into('<i',y,8,-1); al=add(b.blk[al][0],y)
    struct.pack_into('<3i',d,p,-1,sh,al); return add(b.blk[i][0],d)
def faces(n,i):
    d=n.blk[i][1]; p=n.av(i)+4+52+4+16+12; desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); return np.frombuffer(bytes(d[p+18+vs*(desc&0xF)*4:][:tris*6]),'<u2').reshape(-1,3)
