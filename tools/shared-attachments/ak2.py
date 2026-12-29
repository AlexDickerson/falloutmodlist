from ak1 import *
import os
MIR=bool(os.environ.get('MIR'))
def drawparts(w,ks,cell=(420,190),per=9,left=-12,mid=5,slotfree=True):
    out=[]
    for k in ks:
        ps=[x for x in default(w) if O[x]['model'] and (k is None or O[x]['ap']!=O[k]['ap'])]
        b=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps]+([('X',mp(O[k]['model']))] if k else []))
        if MIR: b=([q._replace(points=q.points*np.array([-1.,1,1])) for q in b[0]],*b[1:])
        out.append((sidepic(b[0],cell[0]-3,cell[1]-3,per,left,mid),(O[k]['full'] if k else 'default')+('' if 'X' not in b[2]+b[3] else ' UNPLACED')))
    return out
def sheet(rows,path,cell=(420,190),cols=5):
    n=sum(-(-len(r)//cols) for r in rows); im=Image.new('RGB',(cols*cell[0],n*cell[1]),(24,28,34)); d=ImageDraw.Draw(im); y=0
    for r in rows:
        for i,(a,t) in enumerate(r):
            im.paste(Image.fromarray(a),(i%cols*cell[0],(y+i//cols)*cell[1])); d.text((i%cols*cell[0]+3,(y+i//cols)*cell[1]+2),t,fill='yellow')
        y+=-(-len(r)//cols)
    im.save(path)
def of(w,rx,apn):
    ks=sorted({k for k in FIT[w] if k in C and O[k]['model'] and re.search(apn,O[k]['apn']) and re.search(rx,O[k]['full'])},key=lambda k:O[k]['full']); s={}; 
    for k in ks: s.setdefault(O[k]['model'].lower(),k)
    return list(s.values())
if __name__=='__main__':
    import sys
    if sys.argv[1]=='z': w=('zenit.esp',0x16f); L=[None]+of(w,'','Scope'); sheet([drawparts(w,L)],'/tmp/ak_z.png')
    if sys.argv[1]=='zs': w=('zenit.esp',0x16f); L=[None]+of(w,'PSO|1PN|Dovetail|Kobra|B-13|OKP-7|EXPS3$|Pilad.*Brevis$|Saracen$','Scope'); sheet([drawparts(w,L,per=13)],'/tmp/ak_zs.png')
    if sys.argv[1]=='m': w=('mw1akilo47.esp',1); L=[None]+of(w,'','Scope'); sheet([drawparts(w,L)],'/tmp/ak_m.png')
    if sys.argv[1]=='o': sheet([drawparts(w,[None]+of(w,'','Scope')) for w in G[6:8]+[G[4],G[8]]],'/tmp/ak_o.png')
