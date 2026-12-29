"""Side view and sight picture of shared sights on the other guns, with the numbers in the plugin. othpic.py I OF"""
import sys; I,NN=int(sys.argv[1]),int(sys.argv[2])
from othplug import *
from sheet import sidepic,eyepic
from PIL import Image,ImageDraw
LIST,SKIP,AIM=pickle.load(open('/tmp/othlist.pkl','rb')); gs=SIGHT[I::NN]; im=Image.new('RGB',(6*300,len(gs)*169),(24,28,34)); d=ImageDraw.Draw(im)
def pic(g,n,k,m):
    own=owns(g); w=GUN[g]; ps=dfl(g,own); parts_=ps+[own]; s=stand(w,parts_,'sighted'); fov,off,at,nz=zoom(w,parts_); x,y,z,f,mark,dist,home=AIM[g,n]; b=bld(g,own,[('X',m)],nm); return b[0],s,off+np.array([x,y,z]),f
for r,g in enumerate(gs):
    a=rail_at(g); have=[x for x in SDON if (g,x[0]) in AIM]; dots=[x for x in have if HOM[x[0]][1]<2.2]; mags=[x for x in have if HOM[x[0]][1]>=2.2]
    ch=([x for x in dots if x[0]=='T-1 M2'] or dots)[:1]+([x for x in dots if x[0] in('MRO','Kobra')] or dots[1:])[:1]+([x for x in mags if x[0] in dict(LONG)] or mags)[:1]
    for j,(n,k,m,t) in enumerate(ch):
        sh,s,off,f=pic(g,n,k,m); im.paste(Image.fromarray(sidepic(sh,298,167,34,a[1]-20,a[2]-1)),(j*600,r*169)); im.paste(Image.fromarray(eyepic(sh,s,off,f,298,167)),(j*600+300,r*169)); d.text((j*600+3,r*169+2),'%s %s x%.1f d%.0f (home %.0f)'%(g,t[:18],f,AIM[g,n][5],AIM[g,n][6]),fill='yellow')
im.save('/tmp/op%d.png'%I)
