"""Rail anchors (x, y, top) of the guns in othhosts"""
from othrail import *
res_=pickle.load(open('/tmp/othrail.pkl','rb'))
HAND={'SG552':(.03,4.5,8.77),'G36CA':(.05,10.5,7.66),'AUGCA':(0,26.7,.95),'M244':(0.05,8.,7.15),'NV4':(-.06,5.,7.36),'G3':(.1,22.3,7.49),'CWMP5':(.24,12.4,8.2),'HKMP5':(.3,8.1,6.84),'MWMP5':(.12,24.8,4.8),'XM29':(.2,7.,6.88),'LS6':(0,-8.5,6.1),'AUGA1':(.27,6.6,2.86),'MP9':(0,18.,7.95),'M43':(.05,5.5,6.1),'CS5':(0,9.,6.1),'HECATE':(0,10.5,5.2),'XM109':(0,11.,9.5),'G36C':(.24,10.6,7.65)}
def anchor(g):
    if g in HAND: return HAND[g]
    k,(x,y,lo,r)=res_[g]; return (round(x[0],2),round(min(max(y,r[0]+1.5),r[1]-1.5),1),round(r[2],2))
OWNK={g:v[0] for g,v in res_.items()}
SP={k:v for k,v in SPACE.items()}
def moved(k,m,to):
    """shapes of a shared sight, put with its rail middle at to"""
    _,s,o=SPACE[k[0]]; ms=aim.assemble.build(mo,m,[])[0]; return [q._replace(points=(q.points-np.array(o))*s+np.array(to),part='X') for q in ms if not re.match(r'IronSight|FrontSight|RearSight',q.name)]
if __name__=='__main__':
    import sys
    from sheet import sidepic
    from PIL import Image,ImageDraw
    pick=[x for n in('T-1 M2','EXPS3','ACOG') for x in S if n in O[x[0]]['full']][:3]; gs=list(OWNS); I=int(sys.argv[1]); gs=gs[I*22:I*22+22]; im=Image.new('RGB',(2*4*230,11*150),(24,28,34)); d=ImageDraw.Draw(im)
    for i,g in enumerate(gs):
        a=anchor(g); r,c=i%11,i//11*4; v,b=where(g,OWNK[g]); rest=[s for s in b[0] if s.part!='X']
        for j,sh in enumerate([[s for s in b[0] if s.part=='X']]+[moved(k,m,a) for k,m,_ in pick]):
            im.paste(Image.fromarray(sidepic(rest+sh,228,148,13,a[1]-9.5,a[2]+1)),((c+j)*230,r*150)); d.text(((c+j)*230+2,r*150+1),'%s %s'%(g,'own' if j==0 else ''),fill='yellow')
    im.save('/tmp/oa%d.png'%I)
