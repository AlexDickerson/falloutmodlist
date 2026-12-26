"""Space between each handguard and a shared grip or light on it, on every barrel. gaps.py HOSTINDEX"""
import sys
from furnplan import *
import meshes; from geo2 import line,U,D,R_,L_
from guards import ridge,outer
nm=meshes.newmodels(); DON,_,HOSTAT=pickle.load(open('/tmp/furnmodels.pkl','rb')); G=pickle.load(open('/tmp/guards.pkl','rb'))
hs=[MK,RU,TA,HB,M1,M2,M3,SR,CO,WZ,XP]; 
for h in hs[int(sys.argv[1])::4]:
    for w in reps(h):
        ps=[x for x in default(w) if O[x]['model'] and kind(O[x]['apn']) not in('lower','side','upper') and not O[x]['apn'].endswith('Barrel') and cat(O[x]['apn'])!='sight']
        bars=sorted({mp(O[x]['model']) for x in FIT[w] if x in C and O[x]['apn'].endswith('Barrel') and O[x]['model']})+[v[0] for (hh,_),v in G.items() if hh==h]
        if h==WZ: bars=bars[:1]
        for bm in bars:
            r=[]
            for K,j in(('FgV',3),('FgA',0),('DevR',1),('DevL',1),('DevU',2)):
                if (h,K) not in HOSTAT: continue
                b=aim.assemble.build(nm,base(w),[(x,mp(O[x]['model'])) for x in ps]+[('B',bm),('X',DON[K][j][1])])
                if 'X' in b[3]: r.append(K+' -'); continue
                q=np.concatenate([s.points[np.unique(s.faces)] for s in b[0] if s.part=='X' and not s.effect and len(s.faces)]); g=[[s for s in b[0] if s.part!='X']]; c=(q.min(0)+q.max(0))/2
                if K[:2]=='Fg': t=q[:,2].max(); u=q[q[:,2]>t-.4]; y=(u[:,1].min()+u[:,1].max())/2; z=ridge(g,c[0],y); r.append(K+(' none' if z is None else ' %.2f'%(z-t)))
                elif K=='DevU': z=[30-l[0] for d in(-1.5,-.8,0,.8,1.5) if (l:=line(g,np.array([c[0],c[1]+d,30.]),D))]; r.append(K+(' %.2f'%(q[:,2].min()-max(z)) if z else ' none'))
                else:
                    s=1 if K=='DevR' else -1; z=outer(g,c[1],c[2],s); r.append(K+(' none' if z is None else ' %.2f'%((q[:,0].min()-z) if s>0 else (z-q[:,0].max()))))
            print(h[:8],W[w]['full'][:7],bm.split('/')[-1][:34].ljust(34),r)
