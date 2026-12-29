import sys; sys.path[:0]=['/tmp/m']
from sh1 import *
import numpy as np, assemble, draw
U="/mnt/user-data/uploads/Stream Work/Gun Positions/"
import glob
mo=assemble.Models(*([U+"results/models.zip",U+"results extra/models.zip"]+glob.glob('/mnt/user-data/uploads/Stream Work/Shared Attachments/results*/models.zip')+['/root/w/pass/raw2models.zip']))
mp=lambda n:("meshes/"+n.lower().replace('\\','/')).replace("meshes/meshes/","meshes/")
import pickle
WX=pickle.load(open('/tmp/w/all.pkl','rb'))[0]
base=lambda w: mp(WX[w]['first'] or WX[w]['world'])
def default(w):
    """parts of the default build (or first), only those with models"""
    ob=W[w]['ob']; d=next((x for x in ob if x['default']),ob[0]); out={}
    for i in d['inc']:
        if i in O and not O[i]['inc']: out[O[i]['ap']]=i
    return list(out.values())
def asm(w,parts): return assemble.build(mo,base(w),[(p,mp(O[p]['model'])) for p in parts if O[p]['model']])
if __name__=='__main__':
    from PIL import Image,ImageDraw
    im=Image.new('L',(1800,260*((len(AG)+2)//3))); dr=ImageDraw.Draw(im)
    AG=[w for w in AG if w[0]!="f4nvservicerifleredux.esp" or w[1]==2048]
    for i,w in enumerate(AG):
        d=default(w); b=asm(w,d)
        if not b or not any(len(x.faces) for x in b[0]): print('none',w); continue
        s,p,lost,un=b
        print(W[w]['full'],w[0],'lost',[O[x]['ed'] for x in lost],'un',[O[x]['ed'] for x in un])
        q=lambda n: np.round(p[n][1],2).tolist()+([round(p[n][2],2)] if abs(p[n][2]-1)>.01 else []) if n in p else None
        print('    ',{n:q(n) for n in('p-scope','p-mag','p-grip','p-stock','p-modpistolgrip','p-pistolgrip','p-barrel','p-muzzle','p-modraillower','p-foregrip')if n in p})
        a=draw.side([x for x in s if not x.effect],600,260,14,-14,3)[0]
        im.paste(Image.fromarray(a),(i%3*600,i//3*260)); dr.text((i%3*600+5,i//3*260+3),f"{W[w]['full']} {w[0]}",fill=255)
    im.save('/tmp/side.png')
