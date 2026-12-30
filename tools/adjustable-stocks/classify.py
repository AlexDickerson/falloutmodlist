"""Writes survey.tsv, the group drawings and the counts. The classes were judged from the drawings in survey/all-*.jpg."""
import json,csv,collections
from pathlib import Path
from PIL import Image
rows={r['id']:r for r in json.loads(Path('survey/models.json').read_text())}
S={7:8.4,17:4.8,38:None,44:3.7,55:3.8,58:2.4,70:2.2,73:2.7,90:3.2,94:2.3,99:6.9,124:2.3,128:1.5,129:2.8,154:3.0,156:3.0,162:3.4,164:3.3,167:2.2,168:2.2,
   171:2.4,178:1.9,185:2.8,186:4.0,187:4.4,205:2.0,213:None,215:3.0,217:4.1,222:4.9,233:2.0,235:3.2}
SL={21:None,72:None,74:2.8,75:2.8,76:None,77:9.7,86:2.1,87:2.6,105:2.7,110:2.4,117:2.4,120:2.7,131:None,136:4.2,158:6.5,166:None,173:3.3,175:2.4,177:3.8,
    207:None,208:6.7,224:None,225:3.4,232:None,241:None,244:2.6,246:2.5,247:2.6}
T={52:'body already at the front of its tube',102:'modelled short, only a stub of tube',104:'modelled short, only a stub of tube',107:'modelled short, only a stub of tube',
   111:'tube reaches in only a little (about 1.4 of travel)',113:'modelled short, only a stub of tube',116:'modelled short, only a stub of tube',176:'under 1 unit of travel as modelled'}
C={172:'butt pad and tube are one piece'}
N={4,18,40,56,84,96,108,121,125,137,160,245}
UNSURE={123:'no geometry in the file',194:'body only, no tube in the file',196:'body only, no tube in the file',197:'body only, no tube in the file',198:'body only, no tube in the file'}
D={6:7,34:44,78:77,100:99,133:136,134:136,135:136,155:154,157:156,159:158,163:162,165:164,169:167,170:168,179:177,206:205,209:208,216:215,218:217,223:222,226:225,234:233,236:235}
NOTE={17:'',38:'one piece with its tube: the whole stock moves, as the mod does for its CAR stock',44:'one piece with its tube: the whole stock moves (mod has the folded copy)',
      213:'many shapes; travel not measured',128:'short travel',217:"mod's Folded copy moves 3.0",222:"mod's Folded copy moves 4.0; tested in game at 2.4 and 4.8"}
# one entry per distinct geometry; lengths of one stock stay apart
seen={};copies=collections.defaultdict(list);keep=[]
for i,r in sorted(rows.items()):
    k=r.get('geo') if i not in D and i!=136 else None
    if k and k in seen: copies[seen[k]].append(i); continue
    if k: seen[k]=i
    keep.append(i)
NAMES={'S':'slides as is','SL':'slides after separating loose parts (no cutting)','T':'needs the tube stretched','C':'needs the mesh cut',
       'F':'not adjustable (fixed or folding)','N':'no stock (tube or cap only)','D':'same stock at another length','?':'cannot be judged'}
def cls(i):
    if i in D: return 'D',None,f'another length of #{D[i]}'
    if i in S: return 'S',S[i],NOTE.get(i,'')
    if i in SL: return 'SL',SL[i],NOTE.get(i,'')
    if i in T: return 'T',None,T[i]
    if i in C: return 'C',None,C[i]
    if i in N: return 'N',None,''
    if i in UNSURE: return '?',None,UNSURE[i]
    return 'F',None,''
groups=collections.defaultdict(list)
with open('survey/survey.tsv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f,delimiter='\t'); w.writerow('id group travel_units note model copies_ids found_in'.split())
    for i in keep:
        g,t,note=cls(i); groups[g].append(i)
        if g in('S','SL') and t is None: note=note or 'travel not measured'
        r=rows[i]; w.writerow([i,NAMES[g],'' if t is None else t,note,r['path'],','.join(map(str,copies[i])),'; '.join(sorted(set(r['sources']))[:4])])
def sheet(ids,out):
    ims=[Image.open(f'survey/draw/{i:03d}.png') for i in ids if Path(f'survey/draw/{i:03d}.png').exists()]
    s=Image.new('RGB',(1560,230*((len(ims)+2)//3)),(255,255,255))
    for j,im in enumerate(ims): s.paste(im,((j%3)*520,(j//3)*230))
    s.save(out,quality=88)
# copies share a drawing
for i in keep:
    p=Path(f'survey/draw/{i:03d}.png')
    if not p.exists() and 'geo' in rows[i]:
        twin=[j for j,r in rows.items() if r.get('geo')==rows[i]['geo'] and Path(f'survey/draw/{j:03d}.png').exists()]
        if twin: p.write_bytes(Path(f'survey/draw/{twin[0]:03d}.png').read_bytes())
for g,name in (('S','1-slides'),('SL','2-loose-parts'),('T','3-stretch-tube'),('C','4-cut'),('D','5-other-lengths')):
    ids=groups[g]+(groups['C'] if g=='T' else [])
    if g=='C': continue
    for k in range(0,len(ids),18): sheet(ids[k:k+18],f'survey/group-{name}{"-"+str(k//18+1) if len(ids)>18 else ""}.jpg')
F=groups['F']; sheet(F[::max(1,len(F)//18)][:18],'survey/group-6-not-adjustable-sample.jpg')
for g in NAMES: print(g,NAMES[g],len(groups[g]))
print('models',len(rows),'listed',len(keep))
