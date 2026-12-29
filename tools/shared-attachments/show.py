"""One picture with loaded examples: parts from other guns are orange."""
import sys
from aksheet import *
import pickle
F=ImageDraw.ImageFont.load_default(20) if hasattr(ImageDraw,'ImageFont') else None
from PIL import ImageFont; F=ImageFont.load_default(20)
LIST=pickle.load(open('/tmp/aklist.pkl','rb'))[0]
E=[('M','AK-47 (MW1)',{'Stock':'PT-1','PGrip':'RK-3','Supp':'Hexagon 7','Side':'EXPS3','Vert':'RK-6','Mag':'PMAG'}),('T','Type 56',{'Stock':'CTR','Supp':'PBS-1','Top':'Hawksmoor','Mag':'US Palm'}),('C','AKM (Combined Arms)',{'Stock':'UAS','PGrip':'RK-3','Brake':'DTK-1L','Top':'Battle','Laser':'Perst-4','Mag':'Bakelite'}),('Z7','AK-74M (Zenit)',{'Stock':'FORGE','PGrip':'True-Tac','Supp':'HMRES','Vert':'Bruen Tac','Laser':'5mW'})]
im=Image.new('RGB',(1800,1500),(24,28,34)); d=ImageDraw.Draw(im)
def put_(j,b,t,sub,per,left,mid):
    im.paste(Image.fromarray(sidepic(b[0],895,365,per,left,mid)),(j%2*900,j//2*375)); d.text((j%2*900+10,j//2*375+6),t,fill='yellow',font=F); d.text((j%2*900+10,j//2*375+338),sub,fill='white',font=ImageFont.load_default(16))
for j,(g,t,c) in enumerate(E):
    w=AK[g]; ps=dflt(w); new=[]; names=[]
    for kind,rx in c.items():
        x=next(x for x in LIST if (x[0]==g or g=='Z7' and kind=='PGrip' and x[0]=='Z1') and x[1]==kind and re.search(rx,x[3])); ap=O[x[5]]['ap']; new.append(('X',x[4])); names.append(re.sub(r'^\[.*?\] |^\w+ - ','',x[3]))
        if not any(ap in O[y]['slots'] for y in ps): q=next(y for y in dfl(w,x[5]) if ap in O[y]['slots']); ps=[y for y in ps if O[y]['ap']!=O[q]['ap']]+[q]
        ps=[y for y in ps if O[y]['ap']!=ap]
    b=aim.assemble.build(nm,base(w),[(y,mp(O[y]['model'])) for y in ps if O[y]['model']]+new); print(t,'X' in b[2]+b[3]); put_(j,b,t,', '.join(names),10.3,-27,2)
PL=pickle.load(open('/tmp/pistlist.pkl','rb'))[0]; pm=aim.assemble.Models(*mo.paths,'/tmp/newp.zip')
for j,(g,t,c) in enumerate([('g','Glock 19',{'Sight':'ACRO','Supp':'Lunar 9$','Light':'X300'}),('c9','Beretta M9 (Combined Arms)',{'Sight':'SRO','Supp':'Ti-Rant','Laser':'DBAL'}),('k','Kimber Custom',{'Sight':'407C','Supp':'MK23','Light':'Foxtrot'}),('h','Mk 23',{'Sight':'DeltaPoint','Supp':'Obsidian'})]):
    w=WN[g]; ps=dflt(w); new=[]; names=[]
    for kind,rx in c.items():
        x=next((x for x in PL if x[0]==g and x[1]==kind and re.search(rx,x[3])),None)
        if x is None: print('none',g,kind,rx,[y[3] for y in PL if y[0]==g and y[1]==kind]); continue
        ap=O[x[5]]['ap']; new.append(('X',x[4])); names.append(re.sub(r'^\[.*?\] |^\w+ - ','',x[3]))
        if not any(ap in O[y]['slots'] for y in ps):
            z=[y for y in sorted(FIT[w]) if y in C and ap in O[y]['slots'] and O[y]['model']]
            if z: ps=[y for y in ps if O[y]['ap']!=O[z[0]]['ap']]+[z[0]]
        ps=[y for y in ps if O[y]['ap']!=ap]
    b=aim.assemble.build(pm,base(w),[(y,mp(O[y]['model'])) for y in ps if O[y]['model']]+new); print(t,'X' in b[2]+b[3]); put_(j+4,b,t,', '.join(names),26,-9,1.5)
im.save('/mnt/project-files/shared-attachments/pictures/ak-pistols.png')
