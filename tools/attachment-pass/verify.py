import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
# independent read of the finished plugin, layered over the live winners
import struct,sys,pickle
from collections import Counter,defaultdict
b=open('IronManAttachments.esp','rb').read()
n=struct.unpack_from('<I',b,4)[0];mast=[];i=24;hdr=None
while i<24+n:
    t=b[i:i+4];l=struct.unpack_from('<H',b,i+4)[0];x=b[i+6:i+6+l];i+=6+l
    if t==b'MAST':mast.append(x[:-1].decode('cp1252').lower())
    if t==b'HEDR':hdr=struct.unpack('<fII',x)
recs={};cnt=0
def rk(v): return ((mast+['ironmanattachments.esp'])[v>>24],v&0xffffff)
i=24+n;grps=0
while i<len(b):
    assert b[i:i+4]==b'GRUP';gl=struct.unpack_from('<I',b,i+4)[0];j=i+24;grps+=1
    while j<i+gl:
        t=b[j:j+4].decode();l,f,fid=struct.unpack_from('<III',b,j+4);assert fid>>24<=len(mast),hex(fid)
        assert (t,rk(fid)) not in recs;recs[t,rk(fid)]=(f,b[j+24:j+24+l]);j+=24+l;cnt+=1
    assert j==i+gl;i+=gl
assert i==len(b)
print('masters',len(mast),'records',cnt,'groups',grps,'header',hdr, 'own ids',sorted(hex(k[1][1]) for k in recs if k[1][0]=='ironmanattachments.esp')[-1])
from final import *
order={p:i for i,p in enumerate(ORD)}
bad=[m for m in mast if m not in order];print('unknown masters',bad,'sorted',mast==sorted(mast,key=lambda m:order[m]))
def sb(d):
    i=0
    while i<len(d):
        t=d[i:i+4];l=struct.unpack_from('<H',d,i+4)[0];yield t,d[i+6:i+6+l];i+=6+l
# every form id used must exist
dangle=Counter()
known=set()
for t in db: known|=set(db[t])
known|={k for _,k in recs}
SFE={('selectfire.esp',0x802),('selectfire.esp',0x803)}
SFE|={('selectfire.esp',0x810+n) for n in range(2,16)}
def fchk(v,where):
    if v==0:return
    k=rk(v)
    if k not in known and k not in SFE: dangle[where,k[0]]+=1
new=parse
P={}
for (t,k),(f,d) in recs.items():
    s=list(sb(d))
    if t=='OMOD':
        D=[x for a,x in s if a==b'DATA'][0]
        ni,np=struct.unpack_from('<II',D,0);ns=struct.unpack_from('<I',D,20)[0];o=24+4*ns
        nk=struct.unpack_from('<I',D,o)[0];o+=4+8*nk;inc=[]
        for _ in range(ni):inc.append(rk(struct.unpack_from('<I',D,o)[0]));o+=7
        pr=[D[o+24*q:o+24*q+24] for q in range(np)];assert o+24*np==len(D),(k,o,np,len(D))
        for q in pr:
            if q[0] in(4,6): fchk(struct.unpack_from('<I',q,12)[0],'OMOD prop')
        nm=[x for a,x in s if a==b'FULL'];P[k]=(nm[0][:-1].decode('utf8','replace') if nm else '',pr,rk(struct.unpack_from('<I',D,16)[0]),[rk(struct.unpack_from('<I',x)[0]) for a,x in s if a==b'LNAM'])
        for a,x in s:
            if a in(b'MNAM',):
                for z in struct.unpack('<%dI'%(len(x)//4),x): fchk(z,'OMOD mnam')
    if t=='COBJ':
        for a,x in s:
            if a in(b'CNAM',): fchk(struct.unpack('<I',x)[0],'COBJ')
    if t=='LVLI':
        e=[x for a,x in s if a==b'LVLO'];c=[x[0] for a,x in s if a==b'LLCT'];assert (c or[0])[0]==len(e),k
        for x in e: fchk(struct.unpack_from('<I',x,4)[0],'LVLI')
    for a,x in s:
        if a in(b'FULL',b'DESC') and (len(x)<2 or not all(c>=32 or c in(9,10,13) for c in x[:-1])) and len(x)>1: print('odd text',t,k,x[:20])
print('dangling',dangle)
# final view per gun
def live(k):
    if k in P: return P[k][0],P[k][1],P[k][3]
    return O[k]['full'],[x for x in O[k]['r']['pr']],[O[k]['lnam']] if O[k]['lnam'] else []
def au(pr):
    v=None
    for q in pr:
        if pid(q)==25: v=struct.unpack_from('<I',q,12)[0]
    return v
def kws(k,pr):
    return {(rk if k in P else (lambda v:key(O[k]['p'],v)))(struct.unpack_from('<I',q,12)[0]) for q in pr if q[0]==4 and pid(q)==31 and q[4]==2}
crec=defaultdict(int)
for k in db['COBJ']:
    if ('COBJ',k) in recs:continue
    for t,r in C.items():
        pass
liver={r:t for t,v in C.items() for r,_ in v}
for (t,k),(f,d) in recs.items():
    if t=='COBJ':
        v=struct.unpack('<I',[x for a,x in sb(d) if a==b'CNAM'][0])[0];liver[k]=rk(v) if v else None
for r,t in liver.items():
    if t: crec[t]+=1
allk=set(O)|set(P)
miss=Counter();multi=Counter();ex=defaultdict(list);tiers=Counter()
newfit=defaultdict(set)
for s_,m,i in newrec:
    for w in FW[s_]: newfit[w].add((NAME.lower(),i))
modeof={'Semi':'semi','Select - Full Auto':'auto','Select - 3 Round Burst':'burst','Select - Full Auto & 3 Round Burst':'both','Full Auto':'autoonly','3 Round Burst':'natburst'}
modeof.update({'Select - 2 Round Burst':'burst','Select - Full Auto & 2 Round Burst':'both'})
for w in GUNS:
    if uniq(w):continue
    off=defaultdict(list)
    for k in set(FIT[w])|newfit[w]:
        if crec[k] and live(k)[0] in modeof: off[modeof[live(k)[0]]].append(k)
        if crec[k] and k in O and cat(k)=='receiver' and live(k)[0] not in modeof: ex['craftable receiver with other name'].append((W[w]['full'],live(k)[0],O[k]['ed']))
        if crec[k] and k in O and cat(k) in('paint','charm','reticle','dial','perk'): ex['still offered '+cat(k)].append((W[w]['full'],O[k]['ed']))
    want_=set(want(w) or ())
    for m,v in off.items():
        slots=Counter((O[k]['ap'] if k in O else P[k][2]) for k in v)
        if max(slots.values())>1: ex['two of one mode'].append((W[w]['full'],m,[O[k]['ed'] if k in O else k for k in v]))
    got=set(off)
    if len(want_)>1 and got!=want_: ex['modes differ'].append((W[w]['full'],sorted(want_),sorted(got)))
    if len(got)==1: ex['one choice only'].append((W[w]['full'],got))
for k in P:
    nm,pr,l=live(k);a=au(pr);kk=kws(k,pr);m=modeof.get(nm)
    if m=='semi' and (a==1 or kk&SFE): ex['semi wrong'].append(k)
    if m in KWS and {('selectfire.esp',i) for i in KWS[m]+((0x812,) if '2 Round' in nm else ())}!=kk&SFE: ex['keyword wrong'].append((k,m))
    if m in KWS and a!=1 and not all(baseauto(w) for w in FW.get(k,())): ex['select without auto'].append((k,O.get(k,{}).get('ed')))
for k in SF:
    if k in FW and au(live(k)[1])==1 and not kws(k,live(k)[1])&SFE: ex['old-list auto part without keyword'].append((O[k]['ed'],live(k)[0]))
for a,v in ex.items(): print(len(v),a,v[:14])
