"""Draws the shared parts on every AK: aksheet.py kind [mir]"""
import sys,pickle,types
from aks import *
from PIL import Image,ImageDraw
from sheet import sidepic
DON,PT=pickle.load(open('/tmp/aks.pkl','rb')); nm=aim.assemble.Models(*mo.paths,'/tmp/newa.zip')
def ok(kind,g,d):
    """does this part belong on this gun"""
    dg,k,new,same,title=d
    if dg[0]==g[0]: return False
    if kind in('Supp','Brake') and dg=='Z1' and g in('Z7','B'): return False   # 7.62 devices
    if g=='Z7' and 'L4R' in title: return False        # thinner than the barrel's thread
    if g=='B' and re.search('Perst|NGAL',title): return False      # they reach into the drum
    ks=[x for x in FIT[AK[g]] if x in C and O[x]['ap']==O[part(g,kind,OWN[kind][g])]['ap']]
    if any(re.search(same,re.sub(r'^\[[^\]]*\] ','',O[x]['full'])) for x in ks): return False
    return True
if __name__=='__main__':
    kind=sys.argv[1]; mir='mir' in sys.argv; cell=(300,150); per,left,mid=dict(Stock=(9,-26,1),PGrip=(14,-10,0),Supp=(10,32,3),Brake=(16,34,3),Side=(12,-10,5),Top=(12,-10,5),Vert=(12,10,1),Laser=(14,14,3))[kind]
    gs=list(OWN[kind]); im=Image.new('RGB',(cell[0]*len(DON[kind]),cell[1]*len(gs)),(24,28,34)); d=ImageDraw.Draw(im)
    for r,g in enumerate(gs):
        own=part(g,kind,OWN[kind][g])
        for c,x in enumerate(DON[kind]):
            if not ok(kind,g,x): continue
            b=bld(AK[g],own,[('X',x[2])],nm); s=b[0]; l=left
            if mir: s=[q._replace(points=q.points*np.array([-1.,1,1])) for q in s]
            if kind in('Supp','Brake'): l=anchor(g,kind)[1]-(8 if kind=='Supp' else 6)
            im.paste(Image.fromarray(sidepic(s,cell[0]-3,cell[1]-3,per,l,mid)),(c*cell[0],r*cell[1])); d.text((c*cell[0]+3,r*cell[1]+2),g+' '+x[4]+(' LOST' if 'X' in b[2]+b[3] else ''),fill='yellow')
    im.save('/tmp/as_%s.png'%kind)
