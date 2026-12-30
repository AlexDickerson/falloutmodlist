from pathlib import Path
exec(open(Path(__file__).with_name('analyse.py')).read())
rows=[r for r in json.loads(Path('survey/models.json').read_text()) if 'geo' in r]
S={r['id']:shapes(f"survey/models/{r['id']:03d}.nif") for r in rows}
sig=lambda i: tuple(sorted((len(v),len(f)) for _,v,f in S[i]))
import collections
g=collections.defaultdict(list)
for r in rows: g[sig(r['id'])].append(r['id'])
out=[]
for ids in g.values():
    for a in range(len(ids)):
        for b in range(a+1,len(ids)):
            x=sorted(S[ids[a]],key=lambda s:(len(s[1]),len(s[2]),s[0])); y=sorted(S[ids[b]],key=lambda s:(len(s[1]),len(s[2]),s[0]))
            d=np.concatenate([q[1]-p[1] for p,q in zip(x,y)])
            if np.abs(d[:,[0,2]]).max()>0.08: continue
            dy=d[:,1]; vals=sorted(set(np.round(dy,0)))
            big=dy[np.argmax(np.abs(dy))]
            # every point either stays or moves by the one distance
            if np.all((np.abs(dy)<0.12)|(np.abs(dy-big)<0.12)):
                moved=float((np.abs(dy-big)<0.12).mean())
                out.append((ids[a],ids[b],round(float(big),2) if abs(big)>0.15 else 0.0,round(moved,2)))
json.dump(out,open('survey/dups.json','w'))
R={r['id']:r['path'].split('/meshes/')[-1] for r in rows}
for o in out:
    if o[2]: print(o, R[o[0]].split('/')[-1], R[o[1]].split('/')[-1])
print(len(out),sum(1 for o in out if o[2]))
