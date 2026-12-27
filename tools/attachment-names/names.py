"""New name for every weapon mod and its loose item. Writes names.tsv, loose.tsv and names.pkl."""
import sys
from t1 import *
import norm,unicodedata,os
WORK_=os.environ.get('ATTACHMENT_WORK','/root/w')
kind_=lambda s:norm.kind(s,"")
EX={'perk','legendary','charm','paint','reticle','dial'}
rl=rx(r'receiver')
T={}
for k,o in O.items():
    f=o['full'].strip()
    if not f: continue
    if k in FW or C[k] or o['ws'] or f[0]=='[': T[k]=cat(k)
RCV={'semi','full auto','standard'}
light=lambda f:norm.squeeze(re.sub(r'[“”]|(?<!\d)"','',re.sub(r'^Receiver\s*[-:]\s*','',norm.LABEL.sub('',f))) if norm.LABEL.sub('',f).strip() else f.strip(' []'))
MODE=re.compile(r'(?:Semi|Full Auto|Select - .*|\d Round Burst)$')
def titled1(f):
    for n,t,p,_ in norm.BRANDS: f=norm.squeeze(p.sub(' ',f)) or f
    return f+' Receiver'
def dial(f):   # "[Proficiency] 75%" says nothing without its label, so the label stays as a word
    m=norm.LABEL.match(f)
    if m and f[m.end():].strip().lower()=='none': return 'None'
    return norm.squeeze(m[1]+': '+f[m.end():].replace('"','')) if m and f[m.end():].strip() else light(f)
res={}
for k,ct in T.items():
    f=O[k]['full'].strip();van=VAN(k)
    if ct=='receiver' and (MODE.match(light(f)) or 'ironmanattachments.esp' in O[k]['plugins']): r=dict(new=light(f) if MODE.match(light(f)) or re.search('receiver$',f,re.I) else titled1(light(f)),brands=[],kind='receiver',label=None,dropped=[],zoom=None)
    elif ct in EX or ct=='ammo' and not C[k]: r=dict(new=dial(f) if not van else f,brands=[n for n,t,p,_ in norm.BRANDS if p.search(f)] if ct in('paint','perk','reticle') else [],kind=ct,label=None,dropped=[],zoom=None)
    elif van: r=clean(f,point(k),vanilla=True)
    else: r=clean(f,point(k) if k in FW else '',hints(k),desc=O[k]['desc'],over=OVER)
    res[k]=r
PL={}
for l in open(WORK+'/names/plain.tsv'):
    if l[0]!='#' and l.strip(): a=l.rstrip('\n').split('\t');PL[a[0].lower(),(a[1],)]=a[2]
NAME={k:PL.get((r['new'].lower(),tuple(r['brands'])),r['new']) for k,r in res.items()}
FIX=[]
for l in open(WORK+'/names/fixes.tsv'):
    if l[0]!='#' and l.strip(): q=(l.rstrip('\n').split('\t')+[''])[:3];FIX.append((re.compile(q[0]),q[1],re.compile(q[2],re.I) if q[2] else None))
def fix_text(n):
    for p,x,o in FIX:
        if not o and x!='@GL': n=p.sub(x,n)
    return norm.squeeze(n)
def fix(k,n):
    if VAN(k) or T[k] in('receiver','paint','dial','perk','reticle','charm','legendary'): return n
    for p,x,o in FIX:
        if o and not o.search(O[k]['full']): continue
        if x=='@GL': n=re.sub(r' Foregrip$',' Grenade Launcher',n) if p.search(n) else n
        else: n=p.sub(x,n)
    return norm.squeeze(n)
NAME={k:fix(k,n) for k,n in NAME.items()}
# "[Sights] Standard" on a rifle reads as a scope; the part's editor ID says when it is the iron sights
IRON=re.compile(r'iron_?sight|sights?_?iron',re.I)
NAME={k:re.sub(r'(?<!\w)Scope$','Iron Sights',n) if not VAN(k) and IRON.search(O[k]['ed'] or '') and not re.search('scope',O[k]['full'],re.I) else n for k,n in NAME.items()}
# One product, one kind: where the old name doesn't say the kind, take the one that most copies of the product have
KINDS=[['Suppressor','Compensator','Muzzle Brake','Flash Hider','Muzzle Device'],['Reflex Sight','Holographic Sight','Red Dot Sight','Scope','Sight'],['Laser','Flashlight']]
KIND_RE=[re.compile(r'^(.*\S) ('+'|'.join(g)+r')((?: with .*)?(?: \(.*\))?)$') for g in KINDS]
said=lambda k,w:re.search(w.split()[-1][:5],norm.LABEL.sub('',O[k]['full']),re.I)
guns=lambda k:set(FW.get(k) or O[k]['ws'])
def same_kind():
    at=defaultdict(set)
    for k,n in NAME.items(): at[n].add(k)
    for g,p in zip(KINDS,KIND_RE):
        seen=defaultdict(Counter);hold={}
        for k,n in NAME.items():
            m=p.match(n)
            if not m or not res[k]['brands'] or VAN(k): continue
            q=(tuple(res[k]['brands']),m[1].lower());hold[k]=(q,m)
            seen[q][m[2]]+=(1000 if said(k,m[2]) else 1)*(m[2] not in('Muzzle Device','Sight')) + .001
        for k,(q,m) in hold.items():
            best=seen[q].most_common(1)[0][0]
            n=m[1]+' '+best+m[3]
            if best==m[2] or said(k,m[2]): continue
            if any(O[j]['ap']==O[k]['ap'] and guns(j)&guns(k) for j in at.get(n,())): continue      # that gun has another part of this name
            KINDLOG[NAME[k],n]+=1;NAME[k]=n;at[n].add(k)
KINDLOG=Counter();same_kind()
# Field Inventory tells by these names what an empty place is for
EMPTY=re.compile(r'(?i)no accessory$|(?:no|without)\b.*\b(?:rail|barrel) attachment')
NAME.update({k:O[k]['full'] for k in T if EMPTY.match(O[k]['full'].strip())})
NAME={k:n if VAN(k) or T[k]=='receiver' and MODE.match(n) or T[k] in('paint','dial','perk','reticle','charm','legendary') or EMPTY.match(n) else norm.branded(n,res[k]['brands']) for k,n in NAME.items()}
wset=lambda k:FW.get(k) or O[k]['ws']
def groups():
    G=defaultdict(set)
    for k in T:
        if C[k] and NAME[k]!='None':
            for w in wset(k): G[w,O[k]['ap'],NAME[k].lower()].add(k)
    return [v for v in {frozenset(v) for v in G.values() if len(v)>1} if len({norm.LABEL.sub('',O[k]['full']).strip() for k in v})>1]
def add(n,x):
    if n.endswith(')'): return n[:-1]+', '+x+')'
    return f'{n} ({x})'
SPLIT=[(rx(p),x) for p,x in [(r'\(New\)','New'),(r'\(Classic\)','Classic'),(r'\(CC\)|\(MWII\)','Variant'),(r'\[No Offset\]','No Offset'),(r', Shroud','Shrouded'),(r'non-sts|no sts','Full Screen'),(r'\bE-?Mag\b','Export'),(r'PMagW','Windowed'),(r'(?<!, )(?<!Armacon )Ultimak','Top Rail'),(r'\(AMTAC\)','Long')]]
BASE={k:n.lower() for k,n in NAME.items()}
b=groups();print('groups to split',len(b))
hit={(NAME[k].lower(),x) for g in b for k in g for p,x in SPLIT if p.search(O[k]['full'])}
for k in T:
    if VAN(k): continue
    for p,x in SPLIT:
        if (BASE[k],x) in hit and p.search(O[k]['full']): NAME[k]=add(NAME[k],x)
b=groups();print('after real differences',len(b))
KEY=lambda k:tuple(res[k]['brands'])
tab=defaultdict(set)
for g in b:
    if len({KEY(k) for k in g})>1:
        for k in g: tab[NAME[k].lower()].add(KEY(k))
TY={}
for n,ks in tab.items():
    ks=sorted(ks,key=lambda x:(-sum(NAME[k].lower()==n and KEY(k)==x for k in T),x));i=2 if () in ks else 1
    for x in ks:
        if x: TY[n,x]=i;i+=1
typed=0
for k in T:
    t=TY.get((NAME[k].lower(),KEY(k)))
    if t and not VAN(k): NAME[k]=add(NAME[k],f'Type {t}');typed+=1
b=groups();print('after types',len(b),'typed parts',typed)
for g in b: print('  LEFT',sorted({(O[k]['full'],NAME[k]) for k in g}))
# loose items
for _l in open(WORK_+'/names/guns.tsv',encoding='utf-8').read().split('\n')[1:]:    # guns under the names IronManGunNames gives them
    _r=_l.split('\t')
    if _l and (_r[0],int(_r[1],16)) in W: W[_r[0],int(_r[1],16)]['full']=_r[-1]
def mname(l):
    p,raw,dd,f=db['MISC'][l][-1]; return txt(p,first(dd).get('FULL')).strip()
own=defaultdict(list)
for k in T:
    l=O[k]['lnam']
    if l and l in db['MISC']: own[l].append(k)
tok=lambda s:set(re.findall(r'[a-z0-9.]+',s.lower()))
GOOD=lambda w:W[w]['full'].strip() and not re.search('TestGun|NonPlayable|Unique|Legendary|Turret',W[w]['ed'])
LOOSE={};why={}
for l,ks in own.items():
    old=mname(l)
    if not old: continue
    if l[0].startswith(('fallout4.esm','dlc')):
        n=re.sub(r'\b(\d+) Rd\b',r'\1-Round',re.sub(r'\bMag\b','Magazine',old));LOOSE[l]=n;continue
    if old.lower()=='none': LOOSE[l]='None';continue
    k=max(ks,key=lambda k:(not k[0].startswith('ironmanshared'),k[0]==l[0],len(tok(O[k]['full'])&tok(old))/(1+len(tok(O[k]['full']))),bool(C[k]),k))
    n=NAME[k]
    if T[k]=='receiver' and MODE.match(n): n='Receiver - '+n
    if n=='None': LOOSE[l]='None';continue
    # one item that the shared parts give to several guns is named by the part alone
    if T[k]!='receiver' and any(x[0].startswith('ironmanshared') for x in ks) and len({W[w]['full'].strip() for x in ks for w in (FW.get(x) or O[x]['ws']) if GOOD(w)})>1:
        LOOSE[l]=n;why[l]=(k,0);continue
    gs=Counter(W[w]['full'].strip() for w in (FW.get(k) or O[k]['ws']) if GOOD(w))
    g=next(iter(gs)) if len(gs)==1 else None
    if not g:
        o=old.lower();f=norm.LABEL.sub('',O[k]['full']).strip().lower();m=re.match(r'^\s*[\[(]([^\])]*)[\])]',old)
        c_=[x for x in gs if o.startswith(x.lower()+' ')]
        if c_: g=max(c_,key=len)
        elif m and kind_(m[1])=='other' and m[1].strip().upper()!='CC': g=m[1].strip()
        elif f and o.endswith(' '+f) and '[' not in old: g=re.sub(r'\s*\(CC\)\s*','',old[:-len(f)]).strip(' -:')
        if g and any(p.fullmatch(g) for _,_,p,_ in norm.BRANDS): g=None
    for b in norm.SHOW.values():    # the gun's name already says it
        if g and re.search(r'(?<!\w)'+re.escape(b).replace('S\\&W',r'(?:S\&W|Smith \& Wesson)')+r'(?!\w)',g,re.I): n=norm.squeeze(re.sub(r'(?<!\w)'+re.escape(b)+r' (?=\w)','',n,count=1))
    words=g.split() if g else []
    for i in range(1,len(words)):      # "AK-12 AK-12 Handguard"
        end=' '.join(words[i:])
        if re.search(r'\d',end) and n.lower().startswith(end.lower()+' '): n=n[len(end)+1:];break
    LOOSE[l]=(g+' '+n) if g and not n.lower().startswith(g.lower()) else n
    why[l]=(k,len(gs))
# Leftovers: loose items that no part gives any more, but that old saves may hold
CODE=re.compile(r'^\s*[\[(]([^\])]*)[\])][\s-]*')
for l in db['MISC']:
    old=mname(l);m=CODE.match(old)
    if l in LOOSE or not m: continue
    x,rest=m[1].strip(),old[m.end():].strip();label=kind_(x)!='other' or x.upper()=='CC' or x in('Proficiency','Rate of Fire','Kit','Perks')
    if not rest: LOOSE[l]=x;continue
    if x in('Proficiency','Rate of Fire'): LOOSE[l]=x+': '+rest;continue
    r=clean(old if label else rest,'',[],desc='',over=OVER);n=norm.branded(fix_text(r['new']),r['brands'])
    if re.search('receiver',old,re.I) and not re.search('receiver',n,re.I): n+=' Receiver'
    if any(p.fullmatch(x) for _,_,p,_ in norm.BRANDS): label=True
    LOOSE[l]=n if label or n.lower().startswith(x.lower()) else x+' '+n
def tidy(n):   # a name must never start with a bracket (FallUI reads it as an icon tag), and none keeps a square one
    n=re.sub(r'^Receiver: (?=.*Receiver$)','',n)    # "Receiver: Ricardo Receiver" says it twice
    n=re.sub(r'\bReceiver Receiver\b','Receiver',n);n=re.sub(r'(?<=Receiver Set) Receiver$','',n)
    n=re.sub(r'^\[Weapon\]\s*','',n);n=re.sub(r'^[(\[]([^)\]]*)[)\]]\s*',r'\1 ',n)
    n=re.sub(r': \[(\w+)\] (.+)$',r': \2 (\1)',n);n=re.sub(r'\[([^\]]*)\]',r'(\1)',n)
    n=n.translate(str.maketrans('РХх','PXx'))
    return norm.squeeze(unicodedata.normalize('NFKD',n).encode('ascii','ignore').decode())
NAME={k:tidy(n) for k,n in NAME.items()};LOOSE={k:tidy(n) for k,n in LOOSE.items()}
if __name__=='__main__':
    pickle.dump((T,res,NAME,LOOSE,why),open('names.pkl','wb'))
    ch=[k for k in T if NAME[k]!=O[k]['full']];cl=[l for l in LOOSE if LOOSE[l]!=mname(l)]
    print('parts',len(T),'renamed',len(ch),'loose',len(LOOSE),'renamed',len(cl))
    print('masters of overrides',len({k[0] for k in ch}|{l[0] for l in cl}))
    bad=[NAME[k] for k in T if NAME[k][:1] in '[({|' or '[' in NAME[k] or not NAME[k]];print('bad start',len(bad),bad[:20])
    bad=[x for x in LOOSE.values() if x[:1] in '[({|' or '[' in x or not x];print('bad loose',len(bad),bad[:20])
    import random;random.seed(3)
    for l in random.sample(cl,45): print(mname(l),'=>',LOOSE[l],'|',O[why[l][0]]['full'] if l in why else '')
    print(Counter(len(n)//10*10 for n in LOOSE.values()));print(sorted(LOOSE.values(),key=len)[-8:])
