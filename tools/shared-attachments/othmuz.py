"""Barrel ends of the guns that take shared muzzle devices"""
from othhosts import *
from shared import Mz,MSPACE
GUN.update({'HKMP5K':H_('hk_mp5',0x883),'M590':H_('m590vv',0x21),'SPAS':H_('combinedarmsnv',0x1e4b0),'R870':next(k for k in sorted(W) if k[0]=='dakpoliceshotgun.esp' and any(O[x]['full']=='Suppressor' for x in FIT[k])),'SCARH':H_('boston - fn',0x166),'FAL':next(k for k in sorted(W) if k[0]=='dakfal.esp' and FIT[k]),'STRIKER':next(k for k in sorted(W) if k[0]=='streetsweeper.esp' and FIT[k])})
OWNM={'556':{'SG552':'Lightweight Sup','BOZAR':'Suppressor','M249':'Tactical Supp|Lightweight Sup','SG550':'Lightweight Sup','G36CA':'Tactical Supp','AUGCA':'Tactical Supp','FACTOR':'Suppressor','MALYUK':r'Suppressor"?$','X95':r'Suppressor$','XM29':'Suppressor','FAMAS':'Suppressor$','AUGA1':'Silencer','G36C':'NATO','KREBS':'TGP','M43':'Suppressor'},
'308':{'G3':r'Suppressor$','CS5':'Suppressor','M1A':'Gemt','R700':'AAC','SCARH':'Soundguard','FAL':'Suppressor','EBR':'ZULU'},
'12':{'AA12':'Tactical Supp','ROGUE':'Tactical Supp','ORIGIN':'Suppressor','SPAS':'Combat Supp','M590':'Wrapped|VG6','R870':'Suppressor','STRIKER':'Suppressor'},
'9':{'HKMP5':'Suppressor$','HKMP5K':'Suppressor$','MWMP5':'Tactical Supp','CWMP5':'Sound Supp','UMP':'BSS45'}}
def bore(v):
    y=v[:,1].min(); q=v[v[:,1]<y+1.2]; return (q[:,0].min()+q[:,0].max())/2,y,(q[:,2].min()+q[:,2].max())/2
def moved(k,m,sp,to):
    o=np.array(MSPACE[sp]); return [q._replace(points=q.points-o+np.array(to),part='X') for q in aim.assemble.build(mo,m,[])[0]]
if __name__=='__main__':
    from sheet import sidepic
    from PIL import Image,ImageDraw
    al=[(c,g,rx) for c,d in OWNM.items() for g,rx in d.items()]; im=Image.new('RGB',(2*4*230,17*110),(24,28,34)); dd=ImageDraw.Draw(im); BO={}
    pk={'556':('Saker','51T'),'308':('AAC 762','51T'),'12':('AAC 762','51T'),'9':('AAC 762','51T')}
    for i,(c,g,rx) in enumerate(al):
        ks=[k for k in fits(g,rx,'muzz') if where(g,k)]
        if not ks: print(c,g,'none',[O[k]['full'] for k in fits(g,'','muzz')][:4]); continue
        k=ks[0]; v,b=where(g,k); a=bore(v); BO[g]=(k,a); rest=[s for s in b[0] if s.part!='X' ]; r,cc=i%17,i//17*4
        alls=[(k_,bore(where(g,k_)[0])) for k_ in fits(g,'','muzz') if where(g,k_)]
        print(c,g,O[k]['full'],np.round(a,2).tolist(),'end of gun',round(float(max(s.points[:,1].max() for s in rest if len(s.points) and abs(np.median(s.points[:,2])-a[2])<1.2) if any(len(s.points) and abs(np.median(s.points[:,2])-a[2])<1.2 for s in rest) else 0),2),[np.round(x[1],2).tolist() for x in alls[:5]])
        for j,sh in enumerate([[],[s for s in b[0] if s.part=='X']]+[moved(x[0],x[1],x[3],a) for n in pk[c] for x in Mz if n in O[x[0]]['full']][:2]):
            im.paste(Image.fromarray(sidepic(rest+sh,228,108,16,a[1]-6,a[2])),((cc+j)*230,r*110)); dd.text(((cc+j)*230+2,r*110+1),g if j else g+' bare',fill='yellow')
    im.save('/tmp/om.png'); pickle.dump(BO,open('/tmp/othbore.pkl','wb'))
