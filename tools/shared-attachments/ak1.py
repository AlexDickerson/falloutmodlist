from pk import *
import draw
from sheet import sidepic,Image,ImageDraw
G=[('mw1akilo47.esp',1),('mw1akilo47.esp',0x234),('mw1akilo47.esp',0x235),('zenit.esp',0x16f),('zenit.esp',0x254),('zenit.esp',0x32b),('aks of the wasteland.esp',1),('combinedarmsnv.esp',0x47465),('mwpp19.esp',1),('dlcnukaworld.esm',0x33b60)]
if __name__=='__main__':
    im=Image.new('RGB',(1500,250*5)); d=ImageDraw.Draw(im)
    for i,w in enumerate(G):
        ps=[x for x in default(w) if O[x]['model']]; b=aim.assemble.build(mo,base(w),[(x,mp(O[x]['model'])) for x in ps])
        im.paste(Image.fromarray(sidepic(b[0],745,245,6.2,14,2)),(i%2*750,i//2*250)); d.text((i%2*750+5,i//2*250+3),W[w]['full']+' '+w[0],fill='yellow')
        print('==',W[w]['full'],w[0],'lost',[O[x]['full'] if x in O else x for x in b[2]+b[3]])
        for pt,v in b[1].items():
            if pt.startswith('p-') and not pt.startswith('p-im'): print('   ',pt,np.round(v[1],2).tolist(),'' if abs(v[0]-np.eye(3)).max()<.01 else 'ROT',end=';')
        print()
    im.save('/tmp/ak1.png')
