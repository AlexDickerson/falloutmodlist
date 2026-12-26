"""Draws the M16 guns with the handle, and through each of their own optics and some shared ones, with the offsets of the finished plugin."""
from sheet import *
import ap,sys,struct
fl,ms,rs=ap.rd('/tmp/mod/IronManSharedParts.esp'); K=lambda x:(ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff)
def rows():
    for t,f,_,_,dd in rs:
        if t!='OMOD': continue
        s=dict(subs(dd)); D=s[b'DATA']; a=K(struct.unpack_from('<I',D,16)[0]); mk=[K(x) for x in struct.unpack('<%dI'%(len(s[b'MNAM'])//4),s[b'MNAM'])]
        if a==SC and any(m in W[w]['kw'] for m in mk): yield K(f),s[b'FULL'].rstrip(b'\0').decode('cp1252'),'meshes/'+s[b'MODL'].rstrip(b'\0').decode('cp1252').replace('\\','/').lower(),D
w=('wzxm4.esp',int(sys.argv[1])); SC=next(O[k]['ap'] for k in FIT[w] if O[k]['apn']=='ap_M16_WZXM4_Scope'); L=list(rows()); print(len(L))
own=[l for l in L if l[0][0]=='wzxm4.esp']; sh=[l for l in L if l[0][0]!='wzxm4.esp']; L=own+sh[::max(1,len(sh)//18)]
im=Image.new('RGB',(5*366,6*224),(24,28,34)); d=ImageDraw.Draw(im); parts=hostbuild(w,'ap_M16_WZXM4_Scope')
for i,(k,n,m,D) in enumerate(L[:30]):
    np_,=struct.unpack_from('<I',D,4); ns,=struct.unpack_from('<I',D,20); o=24+4*ns; nk,=struct.unpack_from('<I',D,o); o+=4+8*nk
    q=[D[o+24*j:o+24*j+24] for j in range(np_)]; p_=lambda x:struct.unpack_from('<H',x,8)[0]; f=lambda x:struct.unpack_from('<f',x,12)[0]
    bl=put_(w,parts,m); fov,off,at,_=zoom(w,parts); s=stand(w,parts,'sighted')
    for x in q:
        if p_(x)==67: off=np.array(Zb[K(struct.unpack_from('<I',x,12)[0])][1][3:],float); fov=Zb[K(struct.unpack_from('<I',x,12)[0])][1][0]
    for x in q:
        if p_(x) in(70,71,72): off[p_(x)-70]+=f(x)
        if p_(x)==49: fov=f(x)
    a,b=i%5,i//5; im.paste(Image.fromarray(eyepic(bl[0],s,off,fov)),(a*366,b*224+18)); d.text((a*366+3,b*224+2),f"{'OWN ' if k[0]=='wzxm4.esp' else ''}{n} x{fov:.2f} {'' if 'X' in bl[2] or 1 else bl[3]}"[:52],fill='white',font=F(11))
im.save(f'/tmp/m16-{w[1]}.png')
