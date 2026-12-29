"""Shared magazines on each gun, from the side and from the front."""
import sys,numpy as np
MIR=np.array([float(sys.argv[1]),1,1])
import magswap,shareplug
from sheet import *
from meshes import newmodels
shareplug.solve_all(); shareplug.magmodels(); MN=shareplug.MAGNEW; nm=newmodels()
rows=sorted({(g,n) for g,n,_ in MN}); cols=max(sum(1 for x in MN if x[:2]==r) for r in rows)+1
im=Image.new('RGB',(cols*250,len(rows)*230),(24,28,34)); d=ImageDraw.Draw(im)
for i,(g,n) in enumerate(rows):
    w=reps(g)[0]; host=magswap.HOSTMAG[g,n]; ap=O[host]['ap']; parts=[p for p in default(w) if O[p]['ap']!=ap and O[p]['model']]
    for j,(m,t) in enumerate([(mp(O[host]['model']),'own')]+[(v,O[k[2]]['full'].split('] ')[1]) for k,v in MN.items() if k[:2]==(g,n)]):
        b=aim.assemble.build(nm,base(w),[(p,mp(O[p]['model'])) for p in parts]+[('X',m)]); s=b[0]
        x=np.concatenate([q.points for q in s if q.part=='X' and not q.effect]) if any(q.part=='X' for q in s) else None
        if x is None: print('nothing',g,n,t); continue
        im.paste(Image.fromarray(sidepic([q._replace(points=q.points*MIR) for q in s],246,226,8,(x[:,1].min()+x[:,1].max())/2-15,x[:,2].max()-9)),(j*250,i*230)); d.text((j*250+3,i*230+2),f'{g[:9]} {n} {t[:24]}',fill='yellow' if j else 'white',font=F(11))
im.save('/tmp/mags%s.png'%sys.argv[1]); print(im.size)
