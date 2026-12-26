"""What furniture is shared with what, and where each part sits: every shared part is moved to one common origin, and each gun
gets a connect point there. All lengths in game units."""
from furn2 import *
import pickle
T=pickle.load(open('/tmp/furn.pkl','rb')); RAW='/tmp/raw/'
def part(p,rx,t,apn=None):
    c=[(k,v) for (w,k),v in T.items() if k[0]==p and v[0]==t and re.search(rx,O[k]['full']) and (not apn or re.search(apn,O[k]['apn']))]
    c=list({v[1]:(k,v[1],v) for k,v in c}.values()); assert len(c)==1,(p,rx,t,[(O[x[0]]['full'],x[1]) for x in c]); return c[0]
MK,RU,TA,HB,M1,M2,M3,SR,CO,WZ,XP='mk18.esp','ru556.esp','tactical acr.esp','aac_honeybadger.esp','mw1mike4.esp','mwiim4.esp','mwiiiacharlie.esp','mwiistango25.esp','bo24coslo.esp','wzxm4.esp','combinedarmsexpack.esp'
# stocks: middle of the buffer tube where it leaves the receiver
TUBE={MK:(.28,-3.18,4.30),RU:(.27,-3.18,4.365),M1:(.30,-5.03,3.93),M2:(.29,-1.44,3.99),SR:(.28,-3.3,3.785),CO:(.29,-4.1,5.51),WZ:(.23,-2.91,4.25),XP:(0,-3.0,3.79)}
TUBEH=dict(TUBE); TUBEH[M2]=(.29,-2.9,3.99); TUBEH[SR]=(.28,-4.9,3.785)   # as a host: where the ring at the back of the receiver ends
TUBED=dict(TUBE); FRONT={'Ravage-8':-1.4,'Strike Stock':-1.1,'Corio':-2.6,'Fade Pro':-2.9}   # the MWII stocks start at different places
STOCKS=[(MK,r'Daniel Defense$','DD|Daniel'),(MK,r'SOPMOD$','(?i)sopmod'),(MK,r'VIPER$','(?i)viper'),(MK,r'VLTOR$','VLTOR'),(MK,r'Ultralite$','(?i)ultralite'),(MK,r'Magpul CTR$','CTR'),(MK,'Zulu 2$','Zulu'),(MK,r'Maxim Defense$','Maxim'),(MK,r'\] Tube$','Tube|No Stock|Removed'),
(RU,'Magpul MOE','MOE'),(RU,'Minimalist','Minimalist'),(RU,'FAB','FAB'),(RU,'Mako','Mako'),(M1,'M-16 Stock','M-?16'),(M1,'Invader','Invader'),(M1,'CQS','CQS'),(M2,'Ravage-8','Ravage'),(M2,'Strike Stock','Strike Stock'),(M2,'Corio','Corio'),(M2,'Fade Pro','Fade'),(WZ,'Wire','Wire'),(CO,r'\] Standard',None)]
# pistol grips: top of the grip at the step of the receiver (x, y, z)
GRIPX={MK:.29,RU:.28,TA:.27,M2:.3,SR:.28,CO:.33}
GRIPS=[(MK,'F-1','F-1'),(MK,'FAB','FAB'),(MK,'Skeletonized','Skeleton'),(MK,'Ergo$','Ergo'),(MK,'Comfy','Comfy'),(TA,'Hogue','Hogue'),(TA,'BCM Gun','Gunfighter'),(TA,'Colt A2','A2'),(TA,'Daniel','Daniel'),(M2,'CP90','CP90'),(M2,'ZX','ZX'),(M2,'Phantom','Phantom'),(M2,'D15','D15'),(M2,'XTEN','XTEN')]
# foregrips: ridge of the lower rail, and the middle of the part across
RIDGE={MK:2.28,RU:2.44,TA:2.31,HB:2.73,M1:1.92,M2:1.39,M3:1.70,SR:1.56,CO:3.54,WZ:2.05}
VERT=[(TA,'FUG','FUG'),(TA,'Daniel','Daniel'),(TA,'SHIFT Tact','SHIFT Tac'),(TA,'BCM','BCM'),(TA,'UVG','UVG|VTAC'),(TA,'RVG',r'RVG|\] Magpul$'),(MK,'Troy Grip','Troy'),(MK,'Tango Grip','^Tango'),(MK,'LDAG','LDAG'),(MK,r'\] Fortis','Fortis'),
(RU,'MRVG','MRVG'),(M2,'Operator','Operator'),(M2,'Tilt','Tilt'),(M2,'Pineapple','Pineapple'),(M2,'Warrior','Warrior'),(M2,'Merc','Merc'),(WZ,'SFOD','SFOD')]
ANGL=[(TA,'AFG','AFG|Angled Grip$'),(TA,'Short Angled','Short Angled'),(HB,'Angled grip "Strike','Strike'),(HB,'Angled grip "BCM','Angled grip "BCM'),(M2,'Tiger','Tiger'),(M2,'Edge-47','Edge'),(M2,'Gravedigger','Gravedigger'),(M2,'Sharkfin','Sharkfin')]
# which of the gun's own parts lends the hand position
HOSTV={MK:'Troy Grip',RU:'Troy Grip$',TA:'UVG',HB:'Vertical',M1:'Operator',M2:'Operator',M3:'Skeletal',SR:'Operator',CO:'Vertical Foregrip',WZ:'Foregrip$'}
HOSTA={MK:'Angled Grip',RU:'Angled Grip Light',TA:'AFG',HB:'Angled grip "BCM',M1:'Commando',M2:'Tiger',SR:'Tiger'}
# rail devices: outer face of the handguard right and left, height of the bore, ridge of the top rail
SIDE={MK:(2.45,-1.9,4.43),RU:(2.2,-1.66,4.47),HB:(1.94,-1.39,4.39),TA:(1.90,-1.36,4.42),M2:(2.45,None,3.97),SR:(2.65,None,3.79),XP:(2.1,None,4.0)}
TOP={MK:6.73,RU:6.71,HB:6.78,TA:7.40,M1:6.29,M3:7.65}
RIGHT=[(TA,x,r) for x,r in(('LS117','LS117'),('X300','X300'),('PEQ-15','PEQ-?15'),('Perst','Perst'),('NGAL','NGAL'),('M300C','M300|SureFire SO'))]+[(MK,'Inforce','Inforce')]
LEFT=RIGHT
UPPER=[(TA,x,r) for x,r in(('LS117','LS117'),('PEQ-15','PEQ-?15'),('Perst','Perst'),('NGAL','NGAL'))]
HOSTR={MK:'Flashlight SureFire',RU:'Flashlight Surefire',HB:r'Flashlight "SureFire"$',TA:'X300',M2:'SZ 1MW',SR:'SZ 1MW',XP:'- Flashlight'}
HOSTL={MK:'Flashlight SureFire',RU:'Flashlight Surefire',HB:r'Flashlight "SureFire"$',TA:'X300'}
HOSTU={MK:'PEQ-15',RU:'PEQ-15',HB:r'"DBAL-2"$',TA:'PEQ15|PEQ-15',M1:'5mW',M3:'Schlager'}
def box(m):
    q=np.concatenate([s[1][np.unique(np.asarray(s[2]))] for s in mo(m)[0] if len(s[2]) and not s[3]]); return q
def post(m,ridge):
    q=box(m); v=q[q[:,2]<ridge-1.3]; v=v if len(v)>8 else q[q[:,2]<ridge-.6]; return (q[:,0].min()+q[:,0].max())/2,(v[:,1].min()+v[:,1].max())/2
def whole(m): q=box(m); return tuple((q.min(0)+q.max(0))/2)
if __name__=='__main__':
    for t,L in(('stock',STOCKS),('pistol',GRIPS),('lower',VERT),('lower',ANGL)):
        for p,rx,_ in L: part(p,rx,t)
    for t,L,a in(('side',RIGHT,'Right'),('side',LEFT,'Left')):
        for p,rx,_ in L: part(p,rx,t,a)
    for p,rx,_ in UPPER: part(p,rx,'upper')
    for p,rx in HOSTV.items(): k,m,v=part(p,rx,'lower'); print('V',p,O[k]['full'],v[4],np.round(post(m,RIDGE[p]),2),np.round(box(m).max(0)[2]-RIDGE[p],2))
    for p,rx in HOSTA.items(): k,m,v=part(p,rx,'lower'); print('A',p,O[k]['full'],v[4],np.round(whole(m),2))
    for p,rx in HOSTR.items(): k,m,v=part(p,rx,'side' if p!=M2 else 'upper','Right' if p in(MK,RU,HB,TA) else None); print('R',p,O[k]['full'],np.round(box(m).min(0),2),np.round(box(m).max(0),2))
    for p,rx in HOSTL.items(): k,m,v=part(p,rx,'side','Left'); print('L',p,np.round(box(m).min(0),2),np.round(box(m).max(0),2))
    for p,rx in HOSTU.items(): k,m,v=part(p,rx,'upper'); print('U',p,O[k]['full'],np.round(box(m).min(0),2),np.round(box(m).max(0),2))
