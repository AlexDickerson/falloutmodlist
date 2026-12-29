from offs import *
from PIL import Image,ImageDraw,ImageFont
F=lambda s: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',s)
def tint(a,num,shapes,eff=()):
    im=np.stack([a]*3,-1).astype(np.uint8); mine=np.isin(num,[i for i,s in enumerate(shapes) if s.part=='X'])
    im[mine]=(a[mine][:,None]*np.array([1.,.72,.3])).astype(np.uint8); im[num<0]=(24,28,34); return im
def sidepic(b,w,h,per,left,mid):
    s=[x for x in b if not x.effect]; a,num,_=draw.side(s,w,h,per,left,mid); return tint(a,num,s)
def eyepic(b,s,off,mult,w=360,h=203):
    q=[x for x in seen(b,s[0],s[1]-off)]; q=[x for x in q if not x.effect or x.part=='X' and re.search(r'^Reticle|^:70|ScopeAiming|reticle|HoloTherm.*031',x.name)]
    base=np.tan(np.radians(40))/mult; fov=2*np.degrees(np.arctan(base*3/4)); solid=[x for x in q if not x.effect]
    a,num,z=draw.eye(solid,w,h,fov); im=tint(a,num,solid)
    r=[x for x in q if x.effect]
    if r: 
        a2,n2,_=draw.eye(r,w,h,fov); im[n2>=0]=(im[n2>=0]*.6+np.array([90,10,10])).astype(np.uint8)
    return im
if __name__=='__main__':
    which=[S[i] for i in (4,7,11,19,23)]   # UH-1, ACOG, T-1, OKP? , Kobra
    rows=list(RAIL.items()); im=Image.new('RGB',(5*400,len(rows)*190),(24,28,34)); d=ImageDraw.Draw(im)
    for i,((g,a),r) in enumerate(rows):
        w=reps(g)[1 if a=='ap_M16_WZXM4_Scope' else 0]
        for j,(k,m,_) in enumerate(which):
            z=solve(w,a,k,m)
            if not isinstance(z,tuple): continue
            im.paste(Image.fromarray(sidepic(z[2][0],396,186,14,-6,r[2]+(0 if g!='combinedarmsexpack.esp' else 0))),(j*400,i*190)); d.text((j*400+4,i*190+2),f"{W[w]['full']} {g[:10]} + {O[k]['full']}",fill='white',font=F(11))
    im.save('/tmp/side1.png')
