"""Lower rails of the guns that take shared foregrips"""
from othhosts import *
GUN.update({'F2000':H_('f2000',0xff1)})
OWNG={'SG552':('Vertical Fore','ModRailLower'),'UMP':('Vertical','LowerRail'),'HKMP5':('Tango','RailLower'),'CWMP5':('^\[.*\] ?Foregrip|Foregrip$','ModRailLower'),'F2000':('Daniel','Grip'),'MALYUK':('Vertical','RailLower'),'X95':('Magpul','RailLower'),'AER15':('Vertical','Foregrip'),'KREBS':('Vertical','LowerGrip'),'AA12':('Edge-47','Foregrip'),'KV':('Operator','Foregrip'),'TAQ':('.','ModRailLower')}
import aks
aks.FILES.clear()
DONG=[d for d in aks.P_['Vert']]
def tops(v):
    z=v[:,2].max(); q=v[v[:,2]>z-.5]; return (q[:,0].min()+q[:,0].max())/2,(q[:,1].min()+q[:,1].max())/2,z
def loadg(rx,g):
    k=aks.part(g,'Vert',rx); m=mp(O[k]['model']); full=aks.solid(aks.where(aks.AK[g],k)[2]); v=np.concatenate([s[1] for s in mo(m)[0] if len(s[2]) and not s[3]]); sh=full.min(0)-v.min(0)
    return k,[q._replace(points=q.points+sh-np.array(aks.LOW[g]),part='X') for q in aim.assemble.build(mo,m,[])[0]]
if __name__=='__main__':
    from sheet import sidepic
    from PIL import Image,ImageDraw
    pk=[loadg('RK-0','Z7'),loadg('RK-1','Z7'),loadg('RVG','Z7'),loadg('Operator','M')]
    for k,s in pk: p=np.concatenate([q.points for q in s if not q.effect]); print(O[k]['full'],p.min(0).round(2),p.max(0).round(2))
    im=Image.new('RGB',(6*230,12*140),(24,28,34)); dd=ImageDraw.Draw(im)
    for r,(g,(rx,ap)) in enumerate(OWNG.items()):
        ks=[k for k in fits(g,rx,ap) if where(g,k)]
        if not ks: print(g,'none',[(O[k]['full'],O[k]['apn']) for k in fits(g,'',ap)]); continue
        k=ks[0]; v,b=where(g,k); a=tops(v); print(g,O[k]['full'],np.round(a,2),len(ks)); rest=[s for s in b[0] if s.part!='X']
        for j,sh in enumerate([[],[s for s in b[0] if s.part=='X']]+[[q._replace(points=q.points+np.array(a)) for q in s] for _,s in pk]):
            im.paste(Image.fromarray(sidepic(rest+sh,228,138,16,a[1]-8,a[2]-2)),(j*230,r*140)); dd.text((j*230+2,r*140+1),g,fill='yellow')
    im.save('/tmp/og.png')
