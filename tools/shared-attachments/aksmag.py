from aksheet import *
im=Image.new('RGB',(5*400,3*300),(24,28,34)); d=ImageDraw.Draw(im); L=[(h,None,mp(O[(AK[h][0],MAGH[h][0])]['model']),'own') for h in MAGH]+[(h,dk,new,t) for h,hk,dk,new,t in DON['Mag']]
for j,(h,dk,new,t) in enumerate(L):
    hk=(AK[h][0],MAGH[h][0]); b=bld(AK[h],hk,[('X',new)],nm); s=[q for q in b[0]]
    im.paste(Image.fromarray(sidepic(s,395,295,14,-5,-2)),(j%5*400,j//5*300)); d.text((j%5*400+3,j//5*300+3),h+' '+t+(' LOST' if 'X' in b[2]+b[3] else ''),fill='yellow')
im.save('/tmp/as_Mag.png')
