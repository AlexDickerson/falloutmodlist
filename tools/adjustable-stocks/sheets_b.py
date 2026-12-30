from pathlib import Path
exec(open(Path(__file__).with_name('analyse.py')).read())
rows={r['id']:r for r in json.loads(Path('survey/models.json').read_text())}
COL=[(80,90,110),(215,130,40),(60,150,90),(170,70,150),(60,130,200),(190,60,60),(150,150,40),(90,90,90)]
built=json.loads(Path('survey/built.json').read_text())
W,H=520,170
def draw(path,lo,hi,label):
    img=Image.new('RGB',(W,H),(238,238,238)); g=ImageDraw.Draw(img); K=min((W-20)/(hi[1]-lo[1]),(H-24)/(hi[2]-lo[2])); tris=[]
    for i,(n,v,f) in enumerate(shapes(path)):
        t=v[f]; nr=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]); sh=0.55+0.45*np.abs(nr[:,0])/np.maximum(np.linalg.norm(nr,axis=1),1e-9)
        for k in range(len(f)): tris.append((t[k,:,0].max(),[(10+(q[1]-lo[1])*K,H-5-(q[2]-lo[2])*K) for q in t[k]],tuple(int(x) for x in np.minimum(np.array(COL[i%8])*sh[k]+25,255))))
    for _,p,c in sorted(tris,key=lambda x:x[0]): g.polygon(p,fill=c)
    g.text((4,3),label,fill=(0,0,0)); return img
lines=[]
for i,name,travel,meshes,move,path,src in built:
    paths=[('Extended',path)]+sorted([('Middle' if m.endswith('_mid.nif') else 'Collapsed',f'ready/Adjustable Stocks/meshes/ironman/stocks/{m}') for m in meshes],reverse=True)
    allv=np.concatenate([v for _,p in paths for _,v,_ in shapes(p)]); lo,hi=allv.min(0),allv.max(0)
    line=Image.new('RGB',(W*3,H),(255,255,255))
    for k,(label,p) in enumerate(paths):
        col=k if len(paths)==3 else k*2
        line.paste(draw(p,lo,hi,f'#{i} {name}  {label}  ({rows[i]["path"].split("/")[-1][:28]})'),(col*W,0))
    ImageDraw.Draw(line).line((0,H-1,W*3,H-1),fill=(0,0,0)); lines.append(line)
for k in range(0,len(lines),8):
    part=lines[k:k+8]; s=Image.new('RGB',(W*3,H*len(part)),(255,255,255))
    for j,l in enumerate(part): s.paste(l,(0,j*H))
    s.save(f'survey/built-{k//8+1}.jpg',quality=88)
print(len(lines))
