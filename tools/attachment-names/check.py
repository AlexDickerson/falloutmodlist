"""Rereads the built plugin and compares every record with the one that wins without it: only the name may differ."""
import sys,json,re
from t1 import *
from ap import rd
from record import rawtext
from omod import parse
ME='ironmanattachmentnames.esp'
fl,ms,rs=rd(WORK+'/names/IronManAttachmentNames.esp');info[ME]=(ME,fl,ms)
T,res,N,L,w=pickle.load(open(WORK+'/names/names.pkl','rb'))
TEXT=pickle.load(open(WORK+'/names/texts.pkl','rb'))
bad=[];n=Counter();rank={p:i for i,p in enumerate(info)}
assert fl==0x200 and ms==sorted(ms,key=rank.get),'header'
ids=lambda p,r:([key(p,struct.unpack('<I',x)[0]) if isinstance(x,bytes) else x for x in r]) 
for t,fid,f,raw,dd in rs:
    if t=='TES4': continue
    k=key(ME,fid);p,r0,d0,f0=db[t][k][-1];n[t]+=1
    if k[0]==ME: bad.append((k,'new record'));continue
    a=subs(d0);b=subs(dd)
    want=(N if t=='OMOD' else L).get(k)
    if want is None: want=rawtext(p,first(d0).get('FULL',b'')).decode('cp1252','replace')
    if [x for x,_ in a if x!=b'FULL']!=[x for x,_ in b if x!=b'FULL']: bad.append((k,'fields'));continue
    if (f&~0x40000)!=(f0&~0x40000): bad.append((k,'flags'))
    if [x for x,_ in b].count(b'FULL')!=1 or dict(b)[b'FULL']!=want.encode()+b'\0': bad.append((k,'name'))
    if want[:1] in '[({|' or not want.isascii(): bad.append((k,'name form',want))
    a=[q for q in a if q[0]!=b'FULL'];b=[q for q in b if q[0]!=b'FULL']
    for (x,u),(_,v) in zip(a,b):
        if x==b'DESC':
            if v.rstrip(b'\0')!=(TEXT[k].rstrip(b'\0') if t=='OMOD' and k in TEXT else rawtext(p,u)): bad.append((k,'desc'))
            continue
        if len(u)!=len(v): bad.append((k,x,'size'));continue
        for i in range(len(u)):
            if u[i]!=v[i] and (i<3 or key(p,struct.unpack_from('<I',u,i-3)[0])!=key(ME,struct.unpack_from('<I',v,i-3)[0])): bad.append((k,x,i))
        if x in(b'MNAM',b'FNAM',b'KWDA',b'LNAM',b'PTRN',b'YNAM',b'ZNAM') and t=='OMOD' or x in(b'KWDA',b'PTRN',b'YNAM',b'ZNAM'):
            for i in range(0,len(u)-3,4):
                q,r=struct.unpack_from('<I',u,i)[0],struct.unpack_from('<I',v,i)[0]
                if (q or r) and key(p,q)!=key(ME,r): bad.append((k,x,'form'))
        if t=='OMOD' and x==b'DATA':
            g=lambda pl,s:[key(pl,s['ap'])]+[key(pl,z) for z in s['slots']]+[key(pl,z[0]) for z in s['inc']]+[key(pl,struct.unpack_from('<I',z,12)[0]) if z[0] in(4,6) else z for z in s['pr']]
            if g(p,parse(d0))!=g(ME,parse(dd)): bad.append((k,'data forms'))
if set(TEXT)-{key(ME,f) for t,f,*_ in rs if t=='OMOD'}: bad.append(('descriptions missing',))
print(dict(n),'masters',len(ms),'problems',len(bad),bad[:8])
# rules agreed with the attachment swapping panel
def ape(k): return ed('KYWD',O[k]['ap']) or ''
none=[(O[k]['full'],N[k]) for k in T if re.match(r'(?i)^(\[.*?\]\s*)?(none|no |without )',O[k]['full']) and not re.match('None$|No |Without ',N[k])]
bad+=[(k,'accessory place') for k in T if re.match(r'(?i)no accessory$|(?:no|without)\b.*\b(?:rail|barrel) attachment',O[k]['full'].strip()) and N[k]!=O[k]['full'].strip()]
label=re.compile(r'\s*\[')
left=[(k,n) for t,d in(('OMOD',N),('MISC',L)) for k in db[t] if (t=='MISC' or k in O) and label.match(n:=d.get(k) or rawtext(db[t][k][-1][0],first(db[t][k][-1][2]).get('FULL',b'')).decode('cp1252','replace'))]
print('labels left',len(left),left[:5]);bad+=left
print('empty places renamed otherwise',len(none),none[:8])
acc=[]
for k in T:
    if not C[k]: continue
    e=ape(k).lower()
    for word in('laser','flashlight','bipod','foregrip'):
        if e.endswith('accessory') and re.search(word,O[k]['full'],re.I) and not re.search(word,N[k],re.I): acc.append((e,O[k]['full'],N[k]))
print('accessory words lost',len(acc),acc[:8])
lost=[(k,O[k]['full'],N[k]) for k in T for word in('laser','flashlight') if re.search(word,O[k]['full'],re.I) and not re.search(word+'|^None$|^No |Rail|Combo|Splitter',N[k],re.I)]
print('words lost elsewhere',len(lost),[(a[0],)+(b,c) for a,b,c in lost[:12]])
bad+=[x for x in none if 'Beam' not in x[0]]+acc
if bad: sys.exit('problems: %s'%bad[:8])
