"""Pistols: what is shared, and where each part sits on its own gun."""
from ps5 import *
import offs
from offs import center,zoom,stand
def find(w,rx,apnrx=''):
    c=[k for k in sorted(FIT[w]) if k in C and O[k]['model'] and re.search(rx,O[k]['full']) and re.search(apnrx,O[k]['apn'])]
    m={}; [m.setdefault((O[k]['ap'],mp(O[k]['model'])),k) for k in c]; assert len({x[1] for x in m})==1,(w,rx,[(O[k]['full'],O[k]['apn']) for k in m.values()]); return list(m.values())
def dflt(w):
    d=default(w)
    if w[0]=='9mmpistol.esp':
        for rx in('Standard Receiver','Standard Magazine','Standard Grip'): d+=[next(k for k in sorted(FIT[w]) if O[k]['full']==rx and O[k]['model'])]
    return d
def build(w,extra=(),drop=(),models=None):
    ps=[x for x in dflt(w) if O[x]['model'] and O[x]['ap'] not in drop]; return aim.assemble.build(models or mo,base(w),[(x,mp(O[x]['model'])) for x in ps]+list(extra))
def bb(b,part='X',lim=8.):
    a=[s.points for s in b[0] if s.part==part and not s.effect and len(s.faces)]; near=[x for x in a if x[:,1].min()<lim] or a
    if not a: return None
    v=np.concatenate(near); return v.min(0),v.max(0)
WN={'k':('colt.esp',0x26),'e':('eb_1911.esp',0x808),'g':('glock19x.esp',0xf9b),'p':('sigsauerp320.esp',0xf9b),'m':('mwm19.esp',0x800),'h':('hkm23.esp',0x800),'a':('45autopistol.esp',0xf99),'c1':('combinedarmsnv.esp',0x477f0),
's1':('sidearms of the wasteland.esp',0x167),'c9':('combinedarmsnv.esp',0xa94a),'s9':('sidearms of the wasteland.esp',0x172),'r':('cwraffica.esp',0xf99),'w':('cwmk23.esp',0x742),'n':('9mmpistol.esp',0xf99),'b':('cw9mmpistol.esp',0xfa5),'sb':('sidearms of the wasteland.esp',0x16e),'d':('daksw59.esp',0xd),'t':('combinedarmsnv.esp',0x6c94)}
WN={k:next(x for x in W if x==v) for k,v in WN.items()}
SIGHT=[('k','RMR',''),('p','SRO$',''),('k','FastFire',''),('k','EFLX',''),('p','Deltapoint',''),('p','Docter',''),('p','Romeo 1 PRO',''),('p','Romeo 2$',''),('p','Romeo 2 Shroud',''),('p','Romeo Zero',''),('p','Romeo M17',''),('e','ACRO',''),('m','LP945',''),('m','G.I. Mini',''),('m','Solozero',''),('h','407C','')]
if __name__=='__main__':
    for g,rx,a in SIGHT:
        k=find(WN[g],rx,a)[0]; w=WN[g]; b=build(w,[('X',mp(O[k]['model']))],[O[k]['ap']]); lo,hi=bb(b); rest=build(w,(),[O[k]['ap']]); P,F=merged(rest[0]); t=[top(P,F,y+.01,(-.3,.01,.3)) for y in np.arange(lo[1]+.5,hi[1],.5)]
        q=np.concatenate([s.points for s in b[0] if s.part=='X' and not s.effect and len(s.faces)])
        print(g,O[k]['full'],'box',np.round(lo,2),np.round(hi,2),'slide under it',[round(float(np.nanmedian(x)),2) for x in t],'width by height',[(round(z,2),round(float(np.ptp(q[abs(q[:,2]-z)<.06][:,0])) if (abs(q[:,2]-z)<.06).any() else 0,2)) for z in np.arange(4.5,5.7,.12)],[s.name for s in b[0] if s.part=='X' and s.points[:,1].min()>8])
        try: print('      reticle',np.round(center(b[0],'X')[0],2),center(b[0],'X')[1])
        except Exception as e: print('      no reticle',e,[(s.name,s.effect) for s in b[0] if s.part=='X'])
    for n,w in WN.items():
        for a in sorted({(O[k]['apn'],O[k]['ap']) for k in FIT[w] if k in C and re.search('Muzzle|Scope|Sight|ail|Laser|Under|Acc',O[k]['apn'])}): print(n,a[0],[(O[z]['full']) for z in FIT[w] if a[1] in O[z]['slots']][:6])
