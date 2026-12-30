from pathlib import Path
exec(open(Path(__file__).with_name('analyse.py')).read())
rows=json.loads(Path('survey/models.json').read_text())
COL=[(80,90,110),(215,130,40),(60,150,90),(170,70,150),(60,130,200),(190,60,60),(150,150,40),(90,90,90)]
good=[]
for r in rows:
    try: s=shapes(f"survey/models/{r['id']:03d}.nif")
    except Exception as e: r['error']=repr(e)[:100]; continue
    if not s: r['error']='no geometry in the file'; continue
    r['shapes']=[]; h=hashlib.md5()
    allv=np.concatenate([v for _,v,_ in s]); r['lo'],r['hi']=[round(float(x),2) for x in allv.min(0)],[round(float(x),2) for x in allv.max(0)]
    for name,v,f in s:
        pl=parts(v,f)
        big=sorted(pl,key=len,reverse=True)[:6]
        r['shapes'].append({'name':name,'tris':len(f),'y':[round(float(v[:,1].min()),2),round(float(v[:,1].max()),2)],
            'z':[round(float(v[:,2].min()),2),round(float(v[:,2].max()),2)],'loose':len(pl),
            'big':[[len(q),round(float(v[q,1].min()),1),round(float(v[q,1].max()),1),round(float(v[q,2].min()),1),round(float(v[q,2].max()),1)] for q in big]})
    for name,v,f in sorted(s,key=lambda x:(len(x[2]),x[0])): h.update(np.round((v-allv.min(0))*20).astype(np.int32).tobytes()); h.update(f.tobytes())
    r['geo']=h.hexdigest()[:12]
    good.append((r,s))
# one drawing per distinct shape of model
seen={}
for r,s in good: seen.setdefault(r['geo'],[]).append((r,s))
Path('survey/draw').mkdir(exist_ok=True)
def draw(r,s,K=None,W=520,H=230):
    img=Image.new('RGB',(W,H),(238,238,238)); g=ImageDraw.Draw(img)
    lo,hi=np.array(r['lo']),np.array(r['hi']); K=min((W-20)/max(hi[1]-lo[1],1),(H-40)/max(hi[2]-lo[2],1),22)
    tris=[]
    for i,(name,v,f) in enumerate(s):
        base=np.array(COL[i%len(COL)])
        t=v[f]; nr=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]); l=np.linalg.norm(nr,axis=1); sh=0.55+0.45*np.abs(nr[:,0])/np.maximum(l,1e-9)
        for k in range(len(f)):
            tris.append((t[k,:,0].max(),[(10+(q[1]-lo[1])*K,H-10-(q[2]-lo[2])*K) for q in t[k]],tuple(int(x) for x in np.minimum(base*sh[k]+25,255))))
    for _,p,c in sorted(tris,key=lambda x:x[0]): g.polygon(p,fill=c)
    g.text((6,4),f"#{r['id']} {r['path'].split('/')[-1]}",fill=(0,0,0))
    g.text((6,16),f"{'/'.join(r['path'].split('/')[1:-1])[-60:]}  Y {lo[1]:.1f}..{hi[1]:.1f}",fill=(90,90,90))
    g.text((W-190,4),' '.join(n[:10] for n,_,_ in s)[:32],fill=(90,90,90))
    return img
uniq=[v[0] for v in seen.values()]
uniq.sort(key=lambda x:x[0]['path'])
for r,s in uniq: draw(r,s).save(f"survey/draw/{r['id']:03d}.png")
for k in range(0,len(uniq),18):
    sheet=Image.new('RGB',(1560,230*6),(255,255,255))
    for j,(r,s) in enumerate(uniq[k:k+18]): sheet.paste(Image.open(f"survey/draw/{r['id']:03d}.png"),((j%3)*520,(j//3)*230))
    sheet.save(f"survey/all-{k//18:02d}.jpg",quality=88)
Path('survey/models.json').write_text(json.dumps(rows,indent=1))
Path('survey/uniq.json').write_text(json.dumps([[r['id'] for r,_ in v] for v in seen.values()]))
print(len(rows),'models',len(uniq),'distinct',(len(uniq)+17)//18,'sheets',[ (r['id'],r['path'],r['error']) for r in rows if 'error' in r])
