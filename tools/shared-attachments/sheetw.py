"""The six WZXM4 guns, larger, with a few shared stocks and foregrips."""
from sheet import *
import meshes,pickle,sys,furnbuild as fb
fb.allmodels(); meshes.write(); DON,MK12,HOSTAT=fb.DON,fb.MK12,fb.HOSTAT; pickle.dump((DON,MK12,HOSTAT),open('/tmp/furnmodels.pkl','wb')); nm=meshes.newmodels()
im=Image.new('RGB',(7*330,6*190),(24,28,34)); d=ImageDraw.Draw(im)
for i,w in enumerate(reps(fb.WZ)):
    own=[x for x in default(w) if O[x]['model'] and fb.kind(O[x]['apn'])=='stock']; print(W[w]['full'],[O[x]['full'] for x in own],[O[x]['full'] for x in default(w) if fb.kind(O[x]['apn'])=='barrel'])
    L=[(mp(O[own[0]]['model']) if own else None,None,'own','stock')]+[(DON['Stock'][j][1],None,O[DON['Stock'][j][0]]['full'],'stock') for j in(1,5,9,13)]+[(DON['FgV'][j][1],None,O[DON['FgV'][j][0]]['full'],'lower') for j in(1,3)]
    for j,(m,_,t,kd) in enumerate(L):
        ps=[x for x in default(w) if O[x]['model'] and fb.kind(O[x]['apn'])!=kd]
        b=aim.assemble.build(nm,base(w),[(x,mp(O[x]['model'])) for x in ps]+([('X',m)] if m else []))
        if 'X' in b[3]: print('unplaced',W[w]['full'],t)
        im.paste(Image.fromarray(sidepic(b[0],326,186,12 if kd=='stock' else 11,-25 if kd=='stock' else 6,2)),(j*330,i*190)); d.text((j*330+3,i*190+1),W[w]['full']+' '+t,fill='yellow',font=F(12))
im.save('/tmp/wz.png')
