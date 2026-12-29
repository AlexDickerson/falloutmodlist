"""For every remaining gun: where its own optics sit, on which model's point, and whether a rail with teeth is under them. restrail.py N OF"""
import sys; I,NN=int(sys.argv[1]),int(sys.argv[2])
from offs import *
import railfind,pickle
MOD=re.compile(r'T-?1\b|T-?2\b|EOTech|XPS|Holosun|ACOG|Aimpoint|Romeo|Kobra|MRO|Delta|Trijicon|PK-?A|HAMR|Specter|ELCAN|Vortex|Micro|Reflex|Red ?Dot|Holo|Dot|Cronen|Kazan|DF105|Scope|Bushnel|Leupold|Schmidt|ATACR|Vudu|Razor',re.I)
rows=[r for r in pickle.load(open('/tmp/rows.pkl','rb')) if not r[8] and not r[0].startswith(('dlc','t6m_laser','skb-','mwheavy','munit'))]
out=[]
for r in rows[I::NN]:
    w=r[2]; d=[p for p in default(w) if O[p]['model'] and not re.search('scope|sight|optic',O[p]['apn'],re.I)]
    try: b=asm(w,d)
    except Exception: b=None
    if not b or not b[0]: out.append((w,'EMPTY')); continue
    solid=[s for s in b[0] if not s.effect]; by=defaultdict(list)
    own=[k for k in FIT[w] if k in C and O[k]['model'] and re.search('scope|sight|optic',O[k]['apn'],re.I) and MOD.search(O[k]['full'])]
    for k in own:
        m=mo(mp(O[k]['model']))
        if not m or not m[2]: continue
        try: z=asm(w,d+[k])
        except Exception: continue
        if not z or not z[0] or k in z[3]: by[O[k]['apn'],'unplaced'].append(O[k]['full']); continue
        v=[s.points for s in z[0] if s.part==k and not s.effect and len(s.points)]
        if not v: continue
        v=np.concatenate(v); lo=np.percentile(v[:,2],.5); base=v[v[:,2]<lo+.5]; by[O[k]['apn'],str(m[2][0])[:40]].append((O[k]['full'],round(float((v[:,0].min()+v[:,0].max())/2),2),round(float((base[:,1].min()+base[:,1].max())/2),1),round(float(lo),2)))
    R=[]
    for key_,l in by.items():
        l=[x for x in l if isinstance(x,tuple)]
        if l: x=float(np.median([a[1] for a in l])); R.append((key_,round(x,2),railfind.top(solid,round(x,2),pitch=(.6,.9)),len(l),float(np.median([a[3] for a in l])),float(np.median([a[2] for a in l])),l[:3]))
        else: R.append((key_,'unplaced',len(by[key_])))
    out.append((w,W[w]['full'],R))
pickle.dump(out,open('/tmp/rr%d.pkl'%I,'wb'))
