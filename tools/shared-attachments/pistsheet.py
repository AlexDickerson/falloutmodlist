"""Draws shared parts on every pistol: pistsheet.py kind [index of the donors]"""
import sys
from ps8 import *
import pickle
DON,PT=pickle.load(open('/tmp/pist.pkl','rb')); nm=aim.assemble.Models(*mo.paths,'/tmp/newp.zip')
def slotparts(w,ap):
    d=dflt(w)
    if ap is None or any(ap in O[x]['slots'] for x in d): return [(x,mp(O[x]['model'])) for x in d if O[x]['model'] and O[x]['ap']!=ap]
    z=[x for x in sorted(FIT[w]) if x in C and ap in O[x]['slots'] and O[x]['model']]
    if z: d=[x for x in d if O[x]['ap']!=O[z[0]]['ap']]+[z[0]]
    return [(x,mp(O[x]['model'])) for x in d if O[x]['model'] and O[x]['ap']!=ap]
def pic(h,ap,new,cell=(300,150),per=11,left=-5,mid=4.2):
    b=aim.assemble.build(nm,base(WN[h]),slotparts(WN[h],ap)+[('X',new)]); lost='X' in b[2]+b[3]
    return sidepic(b[0],cell[0]-3,cell[1]-3,per,left,mid),lost
import importlib.util
src=open('/root/w/pass/pist.py').read(); a=src.index("# hosts. sight:"); exec(src[a:src.index("def where(")])
SEE={'Sight':[0,1,2,4,6,8,11,13,15],'Supp':[0,1,2,3,5,6,12],'Brake':[0,1,2],'Light':[0,2,3,4,5],'Laser':[0,1,2,3,4]}
if __name__=='__main__':
    kind=sys.argv[1]; hs=sys.argv[2].split(','); cell=(380,190); mz=kind in('Supp','Brake'); per,left,mid=(20,-4,4.0) if kind=='Sight' else (13,-2,3.5) if mz else (18,1.5,2.0)
    im=Image.new('RGB',(cell[0]*len(SEE[kind]),cell[1]*len(hs)),(24,28,34)); d=ImageDraw.Draw(im)
    for r,h in enumerate(hs):
        o=own(h,kind) or own(h,'Supp' if kind=='Brake' else 'Light')
        for c,i in enumerate(SEE[kind]):
            dh,k,new,same,cal=DON[kind][i]
            if not o: continue
            if cal==9 and H[h]['cal']==45: continue
            a,lost=pic(h,O[o[0]]['ap'],new,cell,per,left,mid); im.paste(Image.fromarray(a),(c*cell[0],r*cell[1])); d.text((c*cell[0]+3,r*cell[1]+2),h+' '+W[WN[h]]['full']+' '+O[k]['full'][:34]+(' UNPLACED' if lost else ''),fill='yellow')
    im.save('/tmp/pp_%s_%s.png'%(kind,hs[0]))
