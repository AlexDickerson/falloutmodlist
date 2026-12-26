"""Side views of the long scopes and muzzle devices as built"""
from othplug import *
from sheet import sidepic
from PIL import Image,ImageDraw
LIST,SKIP,AIM=pickle.load(open('/tmp/othlist.pkl','rb')); 
im=Image.new('RGB',(5*330,11*130),(24,28,34)); d=ImageDraw.Draw(im)
for r,g in enumerate(PRECISE):
    l=[x for x in LIST if x[0]==g and '/others/m200/' in x[4]]
    for c,x in enumerate(l[:5]): b=bld(g,x[5],[('X',x[4])],nm); a=rail_at(g); im.paste(Image.fromarray(sidepic(b[0],328,128,7,a[1]-20,a[2]-1)),(c*330,r*130)); d.text((c*330+2,r*130+1),g+' '+x[3],fill='yellow')
im.save('/tmp/os_long.png')
gs=[g for l in MUZ.values() for g in l]; im=Image.new('RGB',(10*180,len(gs)*70),(24,28,34)); d=ImageDraw.Draw(im)
for r,g in enumerate(gs):
    for c,x in enumerate([x for x in LIST if x[0]==g and x[1]=='Muzzle']): b=bld(g,x[5],[('X',x[4])],nm); a=thread_at(g); im.paste(Image.fromarray(sidepic(b[0],178,68,11,a[1]-4,a[2])),(c*180,r*70)); d.text((c*180+2,r*70+1),g+' '+re.sub(r'^\[.*?\] ','',x[3])[:20],fill='yellow')
im.save('/tmp/os_muz.png')
