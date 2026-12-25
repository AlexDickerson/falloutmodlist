"""Set physical armor of creatures and robots in IronManEnemyStats.esp to the values in creatures.tsv.

Run after every rebuild of that plugin. Changes numbers in place, so size and records stay the same.
usage: PLUGINS=<folder> python3 enemies.py <IronManEnemyStats.esp> <output folder>
"""
import csv
import sys
from data import *

NAME='ironmanenemystats.esp'; DR=AV['DamageResist']; HP=AV['Health']
want={r[0]:float(r[1]) for r in csv.reader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'creatures.tsv')),delimiter='\t') if r and r[0][0]!='#'}
p=esp.Plugin(sys.argv[1],NAME); raw=bytearray(open(sys.argv[1],'rb').read())
rows=[]; seen=collections.Counter()
for sig,form,flags,at,size in p.records(('NPC_','RACE')):
    assert not flags&0x40000
    k=p.key(form); end=at+size; pos=at; f={}
    while pos<end:
        s=p.buf[pos:pos+4].decode(); n=struct.unpack_from('<H',p.buf,pos+4)[0]
        assert s!='XXXX'
        f.setdefault(s,(pos+6,n)); pos+=6+n
    if 'PRPS' not in f: continue
    o,n=f['PRPS']; name=lambda s:edid(k)
    if sig=='RACE':
        race=edid(k)
        target=0 if race in want else None
    else:
        race=edid(p.key(u32(raw,f['RNAM'][0]))); target=want.get(race)
        if struct.unpack_from('<H',raw,f['ACBS'][0]+14)[0]&2: continue     # stats come from a template
    for i in range(o,o+n,8):
        if p.key(u32(raw,i))==DR:
            old=struct.unpack_from('<f',raw,i+4)[0]
            if old and target is None and sig=='NPC_': seen[race,round(old,1)]+=1
            if target is None or old==target or 0<old<5 and race=='MirelurkRace' or sig=='NPC_' and not old and race in('HumanRace','SynthGen2RaceValentine'): continue
            struct.pack_into('<f',raw,i+4,target)
            hp=next((struct.unpack_from('<f',raw,j+4)[0] for j in range(o,o+n,8) if p.key(u32(raw,j))==HP),0)
            rows.append([sig.strip('_'),'%s:%06X'%k,edid(k),race,round(hp),round(old,1),target])
os.makedirs(sys.argv[2],exist_ok=True)
open(os.path.join(sys.argv[2],'IronManEnemyStats.esp'),'wb').write(raw)
with open(os.path.join(sys.argv[2],'enemy-armor.csv'),'w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['type','form','editor id','race','health','armor before','armor now']); w.writerows(rows)
import hashlib
print(len(rows),'values changed',hashlib.md5(raw).hexdigest()); print('left alone:',dict(seen))
