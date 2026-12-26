import sys
from sheet import *
a0,a1=map(int,sys.argv[1:3]); rows=[]
for (g,a),r in list(RAIL.items())[a0:a1]: rows.append((g,a,r,reps(g)[1 if a=='ap_M16_WZXM4_Scope' else 0]))
im=Image.new('RGB',(13*200,len(rows)*2*114)); d=ImageDraw.Draw(im); bad=[]
for i,(g,a,r,w) in enumerate(rows):
    nf=native(w,a)
    for j,(k,m,_) in enumerate(S):
        z=solve(w,a,k,m)
        if not isinstance(z,tuple): bad.append((g,a,O[k]['full'],z)); continue
        off=z[4]+z[0]; f=nf if HOME[k][2]<2.2 else HOME[k][2]
        im.paste(Image.fromarray(eyepic(z[2][0],z[1],off,f,198,112)),(j%13*200,(i*2+j//13)*114)); d.text((j%13*200+2,(i*2+j//13)*114),(g[:7]+' '+O[k]['full'].split('] ')[-1])[:30],fill='yellow',font=F(9))
        # nearest solid thing around the middle of the view
        q=[x for x in seen(z[2][0],z[1][0],z[1][1]-off) if not x.effect]; p=np.concatenate([x.points for x in q]); c=p[(p[:,1]>0)&(np.hypot(p[:,0],p[:,2])<.25*p[:,1])]; n=c[:,1].min()*1.43
        if n<9: bad.append((g,a[-12:],O[k]['full'],'near %.1f cm'%n))
im.save('/tmp/aim%d.png'%a0); print(bad)
