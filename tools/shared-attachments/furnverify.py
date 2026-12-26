"""Reads IronManSharedFurniture.esp back and puts every part on its gun, on every barrel. furnverify.py N OF"""
import sys; I,NN=int(sys.argv[1]),int(sys.argv[2])
from furnplan import *
import meshes,ap
from geo2 import line,U,R_,L_,D
nm=meshes.newmodels(); fl,ms,rs=ap.rd('/tmp/mod/IronManSharedFurniture.esp'); HOSTAT=pickle.load(open('/tmp/furnmodels.pkl','rb'))[2]; G=pickle.load(open('/tmp/guards.pkl','rb')); LIST,_=pickle.load(open('/tmp/furnlist.pkl','rb'))
assert fl==0x200 and not any(t not in('OMOD','COBJ') for t,*_ in rs)
rec={fid&0xffffff:(t,dd) for t,fid,f,raw,dd in rs}; names=Counter(); bad=[]; far=lambda x: 'nan' if x is None else '%.2f'%x
made=[struct.unpack('<I',first(dd)['CNAM'])[0]&0xffffff for t,fid,f,raw,dd in rs if t=='COBJ']; om=[fid&0xffffff for t,fid,*_ in rs if t=='OMOD']
assert sorted(made)==sorted(om) and len(set(om))==len(om); K_=lambda x: (ms[x>>24] if x>>24<len(ms) else 'ME',x&0xffffff)
BAR={}; res_=[]
for n,(h,kind,i,full,model,own,donor) in enumerate(LIST):
    t,dd=rec[i]; f=first(dd); assert f['FULL'].rstrip(b'\0').decode()==full; names[h,kind,full]+=1
    m=('meshes/'+f['MODL'].rstrip(b'\0').decode().replace('\\','/')).lower(); assert os.path.exists('/tmp/mod/'+m),m
    d=f['DATA']; assert K_(struct.unpack_from('<I',d,16)[0])==O[own]['ap'],(full); ns,=struct.unpack_from('<I',d,20); assert (ns>0)==(kind=='Guard'),(full,ns)
    if kind=='Guard': assert ns==len(O[own]['slots'])
    assert [K_(x) for x in struct.unpack('<%dI'%(len(f['MNAM'])//4),f['MNAM'])]==list(O[own]['mk'])
    if n%NN!=I: continue
    for w in reps(h):
        ps=[x for x in default(w) if O[x]['model'] and O[x]['ap']!=O[own]['ap']]; bars=[None]
        if kind[:2] in('Fg','De'):
            bk=[x for x in ps if kind_(O[x]['apn'])=='barrel'] if 0 else [x for x in ps if kind.__class__ and re.search('Barrel$',O[x]['apn'])]
            alt=[mp(O[x]['model']) for x in FIT[w] if x in C and O[x]['apn'].endswith('Barrel') and O[x]['model']]+[v[0] for (hh,_),v in G.items() if hh==h]; bars=sorted(set(alt)) if n%5==I%5 or 1 else bars
            if len(bars)>4: bars=[bars[(n+q*5)%len(bars)] for q in range(4)]
        for bm in bars:
            L=[(x,mp(O[x]['model'])) for x in ps if bm is None or not O[x]['apn'].endswith('Barrel')]+([('B',bm)] if bm else [])+[('X',m)]
            b=aim.assemble.build(nm,base(w),L)
            if 'X' in b[2]+b[3]: 
                if not(h==HB and kind=='DevL' and 'long' not in (bm or '')): bad.append((h,W[w]['full'],kind,full,bm and bm.split('/')[-1])); 
                continue
            if b[2] or 'B' in b[3]: bad.append((h,'lost',b[2:],bm))
print(I,'parts',len(LIST),'unplaced',bad[:12],len(bad),'double names',[x for x in names if names[x]>1])
