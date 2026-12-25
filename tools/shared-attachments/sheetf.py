"""Shared furniture on each gun. sheetf.py KIND [side]"""
import sys
K=sys.argv[1]; MIR=np_=None
from sheet import *
import furnbuild as fb, meshes, pickle
if not os.path.exists('/tmp/furnmodels.pkl') or '--new' in sys.argv:
    fb.allmodels(); meshes.write(); pickle.dump((fb.DON,fb.MK12,fb.HOSTAT),open('/tmp/furnmodels.pkl','wb'))
DON,MK12,HOSTAT=pickle.load(open('/tmp/furnmodels.pkl','rb')); nm=meshes.newmodels(); MIR=np.array([-1. if '--mir' in sys.argv else 1.,1,1])
VIEW={'Stock':(250,150,8.5,-25,1.5),'PGrip':(170,170,12,-8,-1),'FgV':(230,150,9,8,1),'FgA':(230,150,9,8,1),'DevR':(230,130,8,12,4.5),'DevL':(230,130,8,12,4.5),'DevU':(230,120,8,8,7)}[K]
hosts=[p for p,k in HOSTAT if k==K]; only=[a for a in sys.argv if a.startswith('cols=')]; L=DON[K]
if only: a,b=map(int,only[0][5:].split(',')); L=L[a:b]
W_,H_=VIEW[0],VIEW[1]; im=Image.new('RGB',((len(L)+1)*W_,len(hosts)*H_),(24,28,34)); d=ImageDraw.Draw(im); native_=fb
RX={'Stock':'stock','PGrip':'pistol','FgV':'lower','FgA':'lower','DevR':'side','DevL':'side','DevU':'upper'}
for i,p in enumerate(hosts):
    w=reps(p)[0]; pt=HOSTAT[p,K][0]
    drop={RX[K]} if not(K[:3]=='Dev') else {'side','upper'}
    ps=[x for x in default(w) if O[x]['model'] and fb.kind(O[x]['apn']) not in drop]
    own=[x for x in default(w) if O[x]['model'] and fb.kind(O[x]['apn']) in drop]
    if K[:3]=='FgV'[:3]: own=[fb.part(p,(fb.HOSTV if K=='FgV' else fb.HOSTA)[p],'lower')[0]]
    if K=='DevR': own=[fb.part(p,fb.HOSTR[p],'upper' if p==fb.M2 else 'side','Right' if p in(fb.MK,fb.RU,fb.HB,fb.TA) else None)[0]]
    if K=='DevL': own=[fb.part(p,fb.HOSTL[p],'side','Left')[0]]
    if K=='DevU': own=[fb.part(p,fb.HOSTU[p],'upper')[0]]
    for j,(m,t) in enumerate([(mp(O[own[0]]['model']) if own else None,'own')]+[(MK12[k] if K=='Stock' and p==fb.XP else new,O[k]['full']) for k,new,same,o,mm in L]):
        b=aim.assemble.build(nm,base(w),[(x,mp(O[x]['model'])) for x in ps]+([('X',m)] if m else []))
        if 'X' in b[3]+b[2]: print('unplaced',p,t)
        z0=VIEW[4]-(1.4 if p==fb.CO and 0 else 0); im.paste(Image.fromarray(sidepic([q._replace(points=q.points*MIR) for q in b[0]],W_-3,H_-3,VIEW[2],VIEW[3],z0)),(j*W_,i*H_)); d.text((j*W_+3,i*H_+1),(p[:8]+' '+t.split('] ')[-1])[:W_//7],fill='yellow' if j else 'white',font=F(11))
im.save('/tmp/f_%s%s.png'%(K,sys.argv[-1] if only else '')); print(im.size)
