from pathlib import Path
"""Every weapon mod in the load order with its model, recipe and keywords -> survey/omods.json"""
import json,os,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from espio import *
files={f.lower():os.path.join(P,f) for f in os.listdir(P) if f.lower().endswith(('.esp','.esm','.esl'))}
order=[l.strip().lstrip('*') for l in open(P+'/loadorder.txt',encoding='utf-8-sig') if l.strip() and l[0]!='#']
active={l.strip()[1:].lower() for l in open(P+'/plugins.txt',encoding='utf-8-sig') if l.startswith('*')}
omod={};cobj={}
for name in order:
    low=name.lower()
    if low not in files or (low not in active and not low.endswith('.esm')): continue
    ms=header(files[low])[1]
    def full(fid,ms=ms,name=name): i=fid>>24; return f"{(ms[i] if i<len(ms) else name).lower()}|{fid&0xffffff:06x}"
    for t,fid,fl,b in records(files[low],{'OMOD','COBJ'}):
        d=list(subs(b)); x=dict(d)
        ids=lambda v:[full(struct.unpack_from('<I',v,o)[0]) for o in range(0,len(v),4)]
        if t=='OMOD':
            data=x.get('DATA',b'')
            omod[full(fid)]={'src':name,'model':x.get('MODL',b'').rstrip(b'\0').decode('latin1').lower(),'name':x.get('FULL',b'').rstrip(b'\0').decode('cp1252'),
                'edid':x.get('EDID',b'').rstrip(b'\0').decode('latin1'),'ap':full(struct.unpack_from('<I',data,16)[0]) if len(data)>20 else '','mnam':ids(x.get('MNAM',b'')),'fnam':ids(x.get('FNAM',b''))}
        elif 'CNAM' in x:
            cobj[full(fid)]={'src':name,'target':full(struct.unpack('<I',x['CNAM'])[0]),'ctda':sum(t=='CTDA' for t,v in d),'fvpa':'FVPA' in x,'conds':[v.hex() for t,v in d if t=='CTDA']}
json.dump({'omod':omod,'cobj':cobj},open('survey/omods.json','w'))
print(len(omod),len(cobj))
