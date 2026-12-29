"""Shared handguards on each gun, with irons (front sight moved to the handguard's point), a shared foregrip and a light. sheetg.py HOST"""
from sheet import *
import meshes,pickle,sys,furnplan as fp
G=pickle.load(open('/tmp/guards.pkl','rb')); DON,MK12,HOSTAT=pickle.load(open('/tmp/furnmodels.pkl','rb')); nm=meshes.newmodels()
h=[p for p in(fp.MK,fp.RU,fp.M1,fp.M2) if p.startswith(sys.argv[1])][0]; w=reps(h)[0]
S_=next(k for k in FIT[w] if k in C and cat(O[k]['apn'])=='sight' and O[k]['full'].endswith('Standard')); own=fp.part(h,r'\] Standard|DDM4 9.5 RIS"$','barrel')[0]
fg=DON['FgV'][3][1]; dv=DON['DevR'][5][1]
base_=[x for x in default(w) if O[x]['model'] and fp.kind(O[x]['apn']) not in('barrel','side','upper','lower') and cat(O[x]['apn'])!='sight']
def shot(m,tag,fgr,dvc):
    fs=next((q[2][1] for q in nm(m)[1] if q[1]=='P-FrontSight'),np.zeros(3))
    b=aim.assemble.build(nm,base(w),[('X',m)]+[(x,mp(O[x]['model'])) for x in base_]+[('S',mp(O[S_]['model']))]+([('F',fgr)] if fgr else [])+([('D',dvc)] if dvc else []))
    if b[3]: print('unplaced',b[3],tag)
    return [s._replace(points=s.points+fs) if s.part=='S' and s.points[:,1].min()>14 else s for s in b[0]]
L=[(mp(O[own]['model']),'own')]+[(f,O[k]['full']) for (p,k),(f,t) in G.items() if p==h]
W_,H_=520,190; cols=3; rows=(len(L)+cols-1)//cols; im=Image.new('RGB',(cols*W_,rows*H_),(24,28,34)); d=ImageDraw.Draw(im)
for i,(m,t) in enumerate(L):
    s=shot(m,t,fg,dv); x,y=i%cols*W_,i//cols*H_; im.paste(Image.fromarray(sidepic(s,W_-3,H_-3,10.5,3,3.5)),(x,y)); d.text((x+4,y+2),h[:8]+' '+t,fill='yellow' if i else 'white',font=F(12))
im.save('/tmp/g_%s.png'%sys.argv[1])
