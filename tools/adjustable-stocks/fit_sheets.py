import json
from PIL import Image,ImageDraw
import sys
OUT=sys.argv[1] if len(sys.argv)>1 else 'fit'
res=json.load(open(f'{OUT}/result.json'))
CW=430; rows=[]
for gi,e in enumerate(res):
    ims={l:Image.open(f'{OUT}/g{gi}_{l}.png').convert('RGBA') for l in e['lengths']}
    w=max(i.width for i in ims.values()); h=max(i.height for i in ims.values())
    row=Image.new('RGB',(CW*3,h+18),(135,140,148)); d=ImageDraw.Draw(row)
    for k,l in enumerate(('Extended','Middle','Collapsed')):
        if l not in ims: continue
        c=Image.new('RGBA',(w,h),(135,140,148,255)); c.alpha_composite(ims[l],(w-ims[l].width,(h-ims[l].height)//2))   # muzzles line up
        row.paste(c.crop((0,0,CW,h)),(k*CW,18))
        d.text((k*CW+4,3),f"{gi} {e['stock']} - {l} ({e['gun'][2]})",fill=(255,255,0))
        d.line((k*CW,0,k*CW,h+18),fill=(0,0,0),width=2)
    d.line((0,0,CW*3,0),fill=(0,0,0),width=3); rows.append(row)
for k in range(0,len(rows),6):
    part=rows[k:k+6]; s=Image.new('RGB',(CW*3,sum(r.height for r in part)),(135,140,148)); y=0
    for r in part: s.paste(r,(0,y)); y+=r.height
    s.save(f'{OUT}/sheet-{k//6+1}.jpg',quality=90)
print(len(rows),(len(rows)+5)//6)
