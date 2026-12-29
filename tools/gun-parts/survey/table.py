"""Writes barrel-lengths.tsv (every gun's default build and every barrel that fits it) and the length steps per caliber."""
from w import *
import csv
DF,A,B,J=pickle.load(open('Z.pkl','rb'))
# read off the drawings by hand: plugin start, name (or None) -> (chamber, barrel end) in game units
HAND={('g11.esp',None):(5,42.3),('escape from boston - g36.esp',None):(13,32),('fallout4.esm','Pipe Bolt-Action'):(8,26.4),('22pack.esp','.22 Autorevolver'):(5.7,14.4),('rsh-12.esp',None):(6.5,26.6),
('revolvers of the wasteland.esp','Iver Johnson Revolver'):(4.7,8),('mp443.esp',None):(1,12.6),('reaper.esp',None):(4.7,14.4),('welrod.esp',None):(1,19.6),('lockwood300.esp',None):(3,52.1),('policeweaponpack.esp','Rioter Mk1'):(26,71),('sr2.esp',None):(-1,13.5),('f4cw10mmsmg.esp',None):(16,42.8)}
good=lambda v:v and v!='nomodel' and v[0] and v[0]>5
rows=[];un=[]
med=collections.defaultdict(list)
for k,(q,d) in DF.items():
    v=A[k]; h=HAND.get((k[0],q['n']),HAND.get((k[0],None)))
    cm=float(v[0]) if good(v) else (h[1]-h[0])*1.43 if h else None
    if cm is None: un.append((q['n'],k)); continue
    med[q['a']].append(cm); rows.append([k[0],'%06X'%k[1],q['n'],q['a'],'','','default',round(cm,1),'measured' if good(v) else 'by hand'])
for (k,m),v in B.items():
    if good(v): rows.append([k[0],'%06X'%k[1],DF[k][0]['n'],DF[k][0]['a'],m[0],'%06X'%m[1],M[m]['full'] or M[m]['ed'],round(float(v[0]),1),'measured'])
M_={a:float(np.median(v)) for a,v in med.items()}
st=collections.Counter()
for r in rows:
    x=r[7]/M_[r[3]]; r.append('short' if x<.78 else 'long' if x>1.22 else 'medium')
    if not r[4]: st[r[-1]]+=1
rows.sort(key=lambda r:(r[3],r[2],r[0],r[4]!='',r[7]))
with open('/mnt/project-files/gun-sounds/barrels/barrel-lengths.tsv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f,delimiter='\t'); w.writerow('gun_plugin gun_id gun ammo part_plugin part_id part cm source step'.split()); w.writerows(rows)
print(len(rows),'unknown',un,st)
for a in('Ammo556','Munitions_Ammo9mm','Ammo45Caliber','AmmoShotgunShell','Ammo308Caliber'): print(a,round(M_[a]),collections.Counter(r[-1] for r in rows if r[3]==a and not r[4]),[(r[2],r[7]) for r in rows if r[3]==a and not r[4] and r[-1]!='medium'][:14])
