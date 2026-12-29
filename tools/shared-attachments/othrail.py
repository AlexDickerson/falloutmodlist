from othhosts import *
from shared import S,SPACE
# own optic lending slot, keywords, distance; rail height when no teeth were found
OWNS={'SG552':'LP945','AA12':'Kazan','BOZAR':r'Reflex Sight$','M249':'Micro T1','SG550':'Micro T1','P90':'Micro T','G36CA':'Micro T1','M82':'Micro T1','AUGCA':'Micro T1','SV98':'Micro T1','M244':'Dot Sight','FACTOR':'Holosight','NV4':'Reflex','ORIGIN':'Aimpoint','G3':'AimpointPRO','GHB':'Red Dot','KREBS':'EOTech','KV':'Kazan','MALYUK':'XPS-2','TAQ':'SZ Reflex','CWMP5':'Microflex','HKMP5':r'T-1$','MWMP5':'LP945','X95':r'Aimpoint T-1"?','XM29':r'Reflex Sight \(Short','EBR':'Kazan','ROGUE':'Kazan','FAMAS':'Aimpoint T-1','LS6':'Reflex','AUGA1':'Aimpoint T-1','MP9':'^Reflex','AER15':'HS510C','UMP':r'T-1$','M43':'Reflex','AX50':'Aimpoint','CS5':'Reflex','L96':'Aimpoint','HECATE':r'Dot\)','XM109':'Kazan','R700':r'EXPS3$','SRS':'XPS3','G36C':'Aimpoint RDS$','M1A':r'T-1$'}
XZ={}
def rail(g,k):
    v,b=where(g,k); lo=float(np.percentile(v[:,2],.5)); q=v[v[:,2]<lo+.5]; y=float((q[:,1].min()+q[:,1].max())/2); so=[s for s in b[0] if not s.effect and s.part!='X']
    best=None
    for x in(0,.1,.2,.28,.36,-.1):
        for t in railfind.top(so,x,pitch=(.6,.9)):
            if lo+.25<t[2]<lo+.8 and t[0]-3<y<t[1]+3 and (best is None or t[1]-t[0]>best[1]-best[0]): best=t
    if best is None: return None,y,lo,None
    y0,y1,z=best[:3]; p=np.concatenate([s.points for s in so]); p=p[(p[:,1]>y0)&(p[:,1]<y1)&(p[:,2]>z-.3)&(p[:,2]<z+.03)&(abs(p[:,0]-.15)<1.1)]; return (float((p[:,0].min()+p[:,0].max())/2),float(np.ptp(p[:,0]))),y,lo,(round(float(y0),1),round(float(y1),1),float(z))
if __name__=='__main__':
    res_={}
    for g,rx in OWNS.items():
        k=fits(g,rx,'scope|sight|optic'); k=[x for x in k if where(g,x)][0]; r=rail(g,k); res_[g]=(k,r); print(g,O[k]['full'],'x',r[0] and [round(a,2) for a in r[0]],'y %.1f lo %.2f'%r[1:3],r[3])
    pickle.dump(res_,open('/tmp/othrail.pkl','wb'))
