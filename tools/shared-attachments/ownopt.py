"""The M16's own optics: where the reticle stands in the eye before and after the flat top. Also: every reference of a shared part is one its source part or gun has."""
from offs import *
import shareplug,struct
from omod import parse
def pic(w,k,parts,d,m):
    nm=models_(); b=put_(w,parts,m) if m in FILES else aim.assemble.build(nm,base(w),[(p,mp(O[p]['model'])) for p in parts if O[p]['model']]+[('X',m)])
    return b
fl,ms,rs=__import__('ap').rd('/tmp/mod/IronManSharedParts.esp'); own={}
for t,fid,f,raw_,dd in rs:
    k=(ms[fid>>24],fid&0xffffff) if fid>>24<len(ms) else None
    if k: own[k]=dict(subs(dd))
print(len(own))
f3=lambda q:{p[8]:struct.unpack_from('<f',p,12)[0] for p in q}
for k,s in own.items():
    D=s[b'DATA']; ns,=struct.unpack_from('<I',D,20); o=24+4*ns; nk,=struct.unpack_from('<I',D,o); o+=4+8*nk; n,=struct.unpack_from('<I',D,4); q=[D[o+24*j:o+24*j+24] for j in range(n)]
    new={struct.unpack_from('<H',p,8)[0]:round(struct.unpack_from('<f',p,12)[0],3) for p in q if struct.unpack_from('<H',p,8)[0] in(49,70,71,72)}
    old={shareplug.pid(p[1]):round(struct.unpack_from('<f',p[1],12)[0],3) for p in shareplug.props(k) if shareplug.pid(p[1]) in(49,70,71,72)}
    print(O[k]['full'],s[b'MODL'].decode()[-30:],'old',old,'new',new,'slots/attach same',s[b'DATA'][8:16]==db['OMOD'][k][-1][2] if 0 else '')
w=('wzxm4.esp',510); st=stand(w,hostbuild(w,'ap_M16_WZXM4_Scope'),'sighted'); print('eye rotation col z',np.round(st[0][:,2],3))
