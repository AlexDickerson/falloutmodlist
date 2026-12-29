"""Muzzle device class per part, keyed by plugin and form ID: bare, flash (flash hider; the sound plugin treats it as bare), comp, brake, supp. Input: the attachment thread's list."""
import csv,re,collections
D='/mnt/project-files/'
BY={'suppressor':'supp','brake':'brake','compensator':'comp','flash hider':'flash','bare':'bare','thread protector':'bare','bayonet':'bare','choke':'bare'}
# product names and editor IDs left unclear there; from general knowledge of the products, not looked up
RULE=[(r'vendetta precision|daniel defense wave|223cb|jp enterprises|bulletec|fortis|\bvg6|muzzlebrake|long haul 50|bore-490','brake'),
 (r'muzcomp|muzzlecomp|hera lc|pws cqb|slr synergy|socom eliminator|corvus slash|lockshot|leveler|combi muzzle','comp'),
 (r'muzflash|muzzleflash|flash twist|quadflash|kac.?qdc|kac 7.62|aac m4|1flashhider|1_flashhider','flash'),
 (r'.','bare')]
out=[];c=collections.Counter()
for r in csv.DictReader(open(D+'attachment-names/muzzle-and-barrel-parts.tsv',encoding='utf-8-sig'),delimiter='\t'):
    t=r['type']
    if t in('barrel','underbarrel'): continue
    s=(r['original_name']+' '+r['editor_id']).lower(); how='list' if t in BY else 'guess'
    v=BY.get(t) or next(v for p,v in RULE if re.search(p,s))
    if 'guess' in r['guess'] and how=='list': how='list, guessed'
    out.append([r['plugin'],r['form_id'],v,how,r['original_name'],r['guns']]); c[v,how]+=1
for r in csv.DictReader(open(D+'gun-sounds/barrels/suppressed-barrels.tsv',encoding='utf-8'),delimiter='\t'):   # barrels with a built-in suppressor
    out.append([r['plugin'],r['form_id'],'supp','barrel',r['original_name'],'']); c['supp','barrel']+=1
with open(D+'gun-sounds/barrels/muzzle-class.tsv','w',newline='',encoding='utf-8') as f:
    w=csv.writer(f,delimiter='\t'); w.writerow('plugin form_id class source original_name guns'.split()); w.writerows(out)
print(len(out),c)
