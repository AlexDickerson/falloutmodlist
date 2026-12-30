from pathlib import Path
exec(open(Path(__file__).with_name('analyse.py')).read())
import hashlib
rows={r['id']:r for r in json.load(open('survey/models.json'))}
built=json.loads(Path('survey/built.json').read_text())
tail=lambda i: rows[i]['path'].split('meshes/',1)[-1].lower()
md=lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
print('-- source meshes: server against the ones used')
for i in [b[0] for b in built if not b[6]]+[6,34,100,155,157,163,165,169,170,206,216,218,223,234,236]:
    p=Path('server-meshes')/tail(i)
    print(i,'missing' if not p.exists() else 'same' if md(p)==md(f'survey/models/{i:03d}.nif') else 'DIFFERENT',end='; ')
print()
moving={}
for i,name,travel,meshes,move,path,src in built:
    if src: continue
    n=Nif(open(f'survey/models/{i:03d}.nif','rb').read())
    names={n.name(c) for c in move}
    allv=shapes(f'survey/models/{i:03d}.nif')
    # the biggest moving shape tells the stock apart
    cand=[s for s in allv if s[0] in names]; big=max(cand,key=lambda s:len(s[1]))
    moving[i]=big
def fit(a,b):
    """b = s*a + t: the leftover, scale and move"""
    am,bm=a.mean(0),b.mean(0); s=np.sqrt(((b-bm)**2).sum()/max(((a-am)**2).sum(),1e-9))
    return float(np.abs((a-am)*s+bm-b).max()),float(s),bm-s*am
files=sorted(Path('server-meshes/ironman').rglob('*.nif'))
found={}
for p in files:
    try: sh=shapes(str(p))
    except Exception as e: print('unreadable',p,e); continue
    for i,(name,v,f) in moving.items():
        for n2,v2,f2 in sh:
            if len(v2)==len(v) and len(f2)==len(f):
                left,s,t=fit(v,v2)
                if left<0.15: found.setdefault(p.relative_to('server-meshes').as_posix(),[]).append((i,n2,round(s,3),t.round(2).tolist(),round(left,3)))
json.dump(found,open('survey/copies.json','w'),indent=1)
for k,v in found.items(): print(k,v)
print(len(files),'ironman meshes,',len(found),'copy a built stock')
