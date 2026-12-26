"""muzzle-and-barrel-parts.tsv: what each muzzle and barrel part is, for the gun sound work."""
from t1 import *
T,res,N,L,w=pickle.load(open('/root/w/names/names.pkl','rb'))
out=[]
for k,ct in T.items():
    f=O[k]['full'];n=N[k];e=(ed('KYWD',O[k]['ap']) or '').lower();s=f.lower();ty=None;g=''
    if not re.search('muzzle|barrel|suppress|silenc|choke',e+' '+ct): continue
    for r,x in [(r'\bnone\b|no muzzle','bare'),('suppress|silenc','suppressor'),('compensat','compensator'),(r'flash ?(hider|suppressor)|birdcage','flash hider'),('brake','brake'),('choke','choke'),('bayonet','bayonet'),('thread|protector|cap\\b','thread protector'),('gp-?25|m203|m320|underbarrel|launcher|masterkey','underbarrel'),('^none$|no muzzle|\\bnone\\b','bare')]:
        if re.search(r.replace('\\\\','\\'),re.sub(r'flash.?suppressor','flash hider',s)): ty=x;break
    if not ty:
        for r,x in [('suppress','suppressor'),('compensat','compensator'),('flash hider','flash hider'),('brake','brake')]:
            if re.search(r,n.lower()): ty=x;g='type guessed from product or description';break
    if not ty: ty='barrel' if 'barrel' in s or 'barrel' in e or ct=='barrel' else 'unclear';g='' if ty=='barrel' and 'barrel' in s else ('type from attachment point' if ty=='barrel' else 'unclear')
    m=re.search(r"(\d+(?:\.\d+)?) ?(?:\"|''|”|in\b|inch)",f);le=''
    if ty in('barrel','unclear'): le=m[1]+' in' if m else next((x for r,x in [('short|stub|sawed|snub|carbine','short'),('long|extended|sniper','long'),('standard|default|factory','standard')] if re.search(r,s)),'')
    if le and 'in' not in le.split(): g=(g+'; ' if g else '')+'length word taken from name'
    guns=sorted({W[x]['full'] for x in FW.get(k,[]) if W[x]['full'].strip()})
    out.append((k[0],'%06X'%k[1],O[k]['ed'],f,n,ty,le,g,'yes' if C[k] else 'no',e,'; '.join(guns)))
out.sort()
import os
D='/mnt/project-files/attachment-names';os.makedirs(D,exist_ok=True)
open(D+'/muzzle-and-barrel-parts.tsv','w').write('\n'.join('\t'.join(str(c).replace('\t',' ').replace('\n',' ') for c in r) for r in [('plugin','form_id','editor_id','original_name','new_name','type','barrel_length','guess','craftable','attach_point','guns')]+out)+'\n')
print(len(out),Counter(r[5] for r in out),Counter(r[7] for r in out));
import random;random.seed(1)
for r in random.sample(out,25): print(r[3:9])
print([r[3] for r in out if r[5]=='unclear' and r[8]=='yes'][:40])
