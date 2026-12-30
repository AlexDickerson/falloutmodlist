import json,struct,sys,hashlib
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'shared-attachments'))
from nifio import Nif
def own(n,i):
    d=n.blk[i][1]; v=struct.unpack_from('<13f',d,n.av(i)+4); return np.array(v[3:12]).reshape(3,3),np.array(v[:3]),v[12]
def join(a,b): return a[0]@b[0],a[1]+a[2]*a[0]@b[1],a[2]*b[2]
def shapes(path):
    n=Nif(open(path,'rb').read()); w={0:(np.eye(3),np.zeros(3),1.0)}; todo=[0]; out=[]
    while todo:
        i=todo.pop()
        for c in n.kids(i):
            if not 0<=c<len(n.blk): continue
            t=n.blk[c][0]
            if 'TriShape' in t: w[c]=join(w[i],own(n,c))
            elif t.endswith('Node'): w[c]=join(w[i],own(n,c)); todo.append(c); continue
            else: continue
            d=n.blk[c][1]; o=n.av(c)+4; p=o+52+4+16+12
            desc,tris,vs,size=struct.unpack_from('<QIHI',d,p); step=(desc&0xF)*4; full=(desc>>54)&1; p+=18
            if not size or not vs: continue
            a=np.frombuffer(bytes(d[p:p+vs*step]),np.uint8).reshape(vs,step)[:,:12 if full else 6].copy()
            v=a.view('<f4' if full else '<f2').reshape(vs,3).astype(float)
            f=np.frombuffer(bytes(d[p+vs*step:p+vs*step+tris*6]),'<u2').reshape(-1,3).astype(int)
            g=w[c]; out.append((n.name(c),g[1]+g[2]*v@g[0].T,f))
    return out
def parts(v,f):
    """loose parts of a shape: points at the same place count as one"""
    _,weld=np.unique(np.round(v*200).astype(int),axis=0,return_inverse=True); weld=weld.ravel()
    par=list(range(weld.max()+1))
    def root(x):
        while par[x]!=x: par[x]=par[par[x]]; x=par[x]
        return x
    for a,b,c in weld[f]:
        ra=root(a); par[root(b)]=ra; par[root(c)]=ra
    lab=np.array([root(weld[t[0]]) for t in f])
    return [f[lab==l] for l in np.unique(lab)]
