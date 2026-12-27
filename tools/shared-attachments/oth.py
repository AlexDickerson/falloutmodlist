"""Shared parts for the guns outside the AR, pistol and AK sets: the models. New connect points on their receivers and barrels, and the parts that only these guns share"""
from othraw import *
import meshes
from meshes import FILES,put,RAW
from furnbuild import wrap,quat
from magswap import join,inv
import othgrip,othanch
FILES.clear(); OUTO='/tmp/modo/'; EYE=np.eye(3)
ANCH={'P90':(0.,8.6,7.91),'M249':(0.,4.7,8.87),'SV98':(-.03,8.,4.36),'KREBS':(.27,7.5,6.5)}
def rail_at(g): return ANCH.get(g) or othanch.anchor(g)
# where a long scope's rings sit: further forward than a red dot, as far as the rail allows
LONGY={'CS5':14.5,'SV98':9.5,'L96':13.,'R700':20.,'M82':17.,'EBR':20.,'XM109':16.}
THR={'CS5':(0.,52.6,2.52),'SPAS':(-.05,61.3,4.47)}
def thread_at(g): return THR.get(g) or tuple(float(a) for a in bore(where(g,ownm(g))[0]))
def grip_at(g): return tuple(float(a) for a in othgrip.tops(where(g,owng(g))[0]))
R_SP={v[0]:(v[1],v[2]) for v in SPACE.values()}; LSC=.875; R_SP['L']=(LSC,(0,0,0)); M_SP={k:(1.,v) for k,v in MSPACE.items()}; M_SP['N']=(1.,(0,0,0))
from shared import SPACE as _s
SIGHTS=['AEMS','EXPS3','Romeo 8T','UH-1','HAMR','ACOG','SpecterDR','CompM4S','T-1 M2','Delta Point','MRO','ACRO','Kobra','HE510C','BRAVO4']
SAME={'EXPS3':r'XPS|EOTech','T-1 M2':r'T-?1\b|T-?2\b','ACOG':r'ACOG|TA\d\d','SpecterDR':'(?i)spect(er|re)|elcan','Kobra':'Kobra|EKP','CompM4S':r'Comp ?M[24]|Aimpoint ?PRO','AEMS':'AEMS','Romeo 8T':'8T','UH-1':'UH-1','HAMR':'HAMR','Delta Point':'(?i)delta','MRO':'MRO','ACRO':'(?i)acro','HE510C':'510','BRAVO4':'(?i)bravo','CQBSS':'CQBSS'}
def sights(): return [(n,k,meshes.NEW[m,'C-IM_Rail_'+SPACE[k[0]][0]]) for n in SIGHTS for k,m,_ in S if n in O[k]['full']]
MUZN={'556':['Saker','SOCOM-556 RC2','NT-4','Ultra','AAC 5.56','51T','Fortis RED','SF3P','KX3','VP-09'],'308':['AAC 762','Hybrid 46','51T','Fortis RED'],'12':[],'9':[]}
def oldmuz(c): return [(k,meshes.NEW[m,'C-IM_Thread_'+sp],sup) for n in MUZN[c] for k,m,rx,sp,sup in Mz if n in O[k]['full']]
SHOT={'SHOT':('AA12','ROGUE','ORIGIN','SPAS','M590','R870')}
PRECISE=('AX50','CS5','L96','XM109','R700','SRS','M82','SV98','EBR','M1A','G3'); FEW=('SRS','R700','M1A')   # FEW have enough red dots of their own
LMG=('M249','BOZAR','FACTOR')
NEWD={}   # new donors: (kind, part) -> model
def newparts():
    o0=None
    for t,k in donors():
        m=mp(O[k]['model']); n=Nif(open(RAW+m,'rb').read()); g={'long':'M200','12':'KV','308':'SCARH'}.get(t) or ('CWMP5' if 'cwmp5' in m else 'MWMP5' if 'mpapa5' in m else 'HKMP5')
        v,b=where(g,k); raw_=np.concatenate([s[1] for s in mo(m)[0] if len(s[2]) and not s[3]]); sc=float(np.median(np.ptp(v,axis=0)/np.ptp(raw_,axis=0))); sh=v.min(0)-sc*raw_.min(0); assert abs(v.max(0)-sc*raw_.max(0)-sh).max()<.02 and (abs(sc-(LSC if t=='long' else 1))<.002),(m,sh,sc)
        if t=='long':
            q=v[v[:,2]<np.percentile(v[:,2],.5)+.6]; o=np.array([0.,(q[:,1].min()+q[:,1].max())/2,8.62])
        else:
            o=np.array(bore(v))
            if t=='12': o[[0,2]]=sh[[0,2]]      # the model's own origin is its bore: the SA Schweigen DX and MX-50 hang below it
        if t in('12','9') and 0: pass
        wrap(n,[-float(a) for a in (o-sh)/sc]); ch='C-IM_Rail_L' if t=='long' else 'C-IM_Thread_N'; n.set_child(ch); new='meshes/ironman/shared/others/%s/%s'%(g.lower(),m.split('/')[-1]); assert new not in FILES; put(new,n,m); NEWD[t,k]=new
PT={}; MISS=[]
def hostpoint(g,own,to,sp,pre):
    b=bld(g,own); pt=point(own); at=b[1].get(pt); assert at is not None,(g,pt,sorted(b[1])); c=carriers(g,pt)
    for m in c:
        if not os.path.exists(RAW+m): MISS.append((g,m)); continue
        q=mo(m); p=next(p for p in q[1] if p[1].lower()==pt); 
        for s,(k,o) in sp.items():
            rel=join(inv(at),(EYE,np.array(to,float)-k*np.array(o,float),k)); new=join(p[2],rel); PT.setdefault(m,{}); nm_='P-IM_'+pre+('_'+s if s else ''); old=PT[m].get(nm_)
            if old: assert abs(np.array(old[1][1])-new[1]).max()<.35,(m,nm_,g,old[1][1],new[1]); continue
            PT[m][nm_]=(p[0],new,g)
LIVE=[d for d in('/tmp/mod/','/tmp/modp/','/tmp/moda/')]
def hosts():
    for g in SIGHT: hostpoint(g,owns(g),rail_at(g),{k:v for k,v in R_SP.items() if k!='L'},'Rail'); a=rail_at(g); hostpoint(g,owns(g),(a[0],LONGY.get(g,a[1]),a[2]),{'L':R_SP['L']},'Rail')
    for c,l in MUZ.items():
        for g in l: hostpoint(g,ownm(g),thread_at(g),M_SP,'Thread')
    for g in GRP: hostpoint(g,owng(g),grip_at(g),{'':(1.,(0,0,0))},'Lower')
    for m,l in PT.items():
        o=[d for d in LIVE if os.path.exists(d+m)]; assert len(o)<2,(m,o); n=Nif(open((o[0] if o else RAW)+m,'rb').read()); have={x[1] for x in n.parents()}; new=[(bo,nm_,quat(j[0]),tuple(float(a) for a in j[1]),float(j[2])) for nm_,(bo,j,g) in l.items() if nm_ not in have]
        if o: print('also changed for another set',m,o)
        if new: n.add_parents(new); put(m,n,m)
def write(out=OUTO,z='/tmp/newo.zip'):
    import shutil,zipfile,cm; shutil.rmtree(out,ignore_errors=True)
    with zipfile.ZipFile(z,'w',zipfile.ZIP_STORED) as f:
        for p,(d,_) in FILES.items(): os.makedirs(os.path.dirname(out+p),exist_ok=True); open(out+p,'wb').write(d); assert Nif(d).out()==d; f.writestr(p+'.pickle',pickle.dumps(cm.shrink(d)))
if __name__=='__main__':
    newparts(); hosts(); write(); print('files',len(FILES),'guns',len(PT),'missing',len(MISS),MISS[:3]); print({g:np.round(thread_at(g),2).tolist() for l in MUZ.values() for g in l}); print({g:rail_at(g) for g in SIGHT}); pickle.dump((NEWD,PT),open('/tmp/oth.pkl','wb'))
