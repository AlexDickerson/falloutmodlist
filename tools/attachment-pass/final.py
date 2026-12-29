import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
from build3 import *
import csv,hashlib
import os
# EXAMPLES=plugin|id,... builds the one receiver for those guns only, to try a few before all of them
EXAMPLES={(p.lower(),int(i,16)) for p,i in (x.split('|') for x in os.environ.get('EXAMPLES','').split(',') if x)}
# guns-modes.tsv is the one table of each gun's fire modes
for row in csv.reader((l for l in open('guns-modes.tsv',encoding='utf-8') if not l.startswith('#')),delimiter='\t'):
    if row[0]=='plugin': continue
    w=(row[0],int(row[1],16))
    if w in MODE and (not EXAMPLES or w in EXAMPLES): MODE[w]=(set(row[4].split('/')),)+tuple(MODE[w][1:])
OUTR={'WEAP':{},'OMOD':{},'MISC':{},'COBJ':{},'LVLI':{}}
LOG=[]
B93_DELAY=0.2   # seconds between shots; the 93R has 0.55 and the Auto-9 0.4, meant for a burst per pull. Most semi pistols have 0.2
SLUGS={('weaponbalance.esp',0x901),('weaponbalance.esp',0x902),('weaponbalance.esp',0x903)}
nonu=lambda k:[w for w in FW[k] if not uniq(w)and 'TestGun' not in W[w]['ed'] and want(w)]
# The Combined Arms AKM sets its fire mode in two slots, so a semi part in one left the other's switch in place. Only its
# receiver slot does it now; the parts of the other one stay on the guns that have them, and do nothing.
IDLE={('combinedarmsnv.esp',0x9665),('combinedarmsnv.esp',0x9666)}
# The Laser Musket's capacitors set how often it can be cranked. That is its magazine, so they stay as they are (Alex).
CRANK={('fallout4.esm',i) for i in (0x2C0D3,0x4455F,0x44560,0xA0667,0xA0668)}
for d in (KEEP,CLONE,MAKE,SOFT):
    for k in CRANK: d.pop(k,None)
typ={}
for k,m in KEEP.items(): typ[k]=m
for k,(s_,m) in MAKE.items(): typ[k]=m
def wanted(k,m):
    ws=nonu(k) or [w for w in FW[k] if want(w)]
    if m=='semi': return any('semi' in want(w) for w in ws) or not ws
    if m in('auto','both'): return any('auto' in want(w) for w in ws) or not ws
    if m=='burst': return any('burst' in want(w) for w in ws) or not ws
    return True
OFFER={}   # (gun,slot) -> kept choices
newrec=[]  # (source,mode,id)
nid=0x800
# form IDs stay the same between builds: ids.json is part of the source
import json
IDS={tuple(k):v for k,v in json.load(open('ids.json'))} if os.path.exists('ids.json') else {}
def fid(*key):
    if key not in IDS: IDS[key]=max(list(IDS.values())+[0x7F0])//16*16+16
    return IDS[key]
for s_,m in sorted(NEW): newrec.append((s_,m,fid('receiver',s_[0],s_[1],m)))
cand={k:m for k,m in typ.items() if m!='one' and wanted(k,m) and k not in IDLE}
allc=[(FW[k],O[k]['ap'],k,m) for k,m in cand.items()]+[(FW[s_],O[s_]['ap'],('new',i),m) for s_,m,i in newrec]
for ws,a,k,m in allc:
    for w in ws: OFFER.setdefault((w,a),{})[k]=m
choice=set()
for v in OFFER.values():
    if len(set(v.values()))>1: choice|=set(v)
def norm(k,m,base=None):
    """properties of a receiver that is kept: fire mode and handling only"""
    pl=props(k);f=O[k]['full'];sem=COMPW.get(k,(set(),0))[0]
    drop={7,8,10,29,30,79,83,90}
    if 'semi' in COMPW.get(k,(set(),0))[0] and m!='one': drop|={2,3}
    if TIER.search(f) and m in('one','semi','autoonly'): drop|=ST
    if m=='one' and not TIER.search(f): return pl
    return [q for q in pl if pid(q[1]) not in drop]
def addkw(pl,m,k):
    if m in KWS:
        pl=list(pl)
        # SelectFire.esp 000810 + n sets a burst of n rounds; without it a burst is 3
        for i in KWS[m]+((0x810+rounds(k),) if m!='auto' and rounds(k)!=3 else ()):
            if not hasform([q for q in pl if len(q)==2],('selectfire.esp',i)): pl.append(kwprop(('selectfire.esp',i)))
    return pl
def isautop(q): return len(q)==2 and pid(q[1])==25
def semi_from(k):
    drop={AUTOKW}|{('fallout4.esm',x) for x in ()}
    out=[]
    for q in norm(k,'semi'):
        if isautop(q): continue
        if pid(q[1])==31 and key(q[0],struct.unpack_from('<I',q[1],12)[0]) in SEMIDROP: continue
        out.append(q)
    if all(baseauto(w) for w in FW[k]):
        out.append(('',struct.pack('<B3xB3xH2x',2,0,25)+struct.pack('<III',0,0,0)))
        if any(AUTOKW in W[w]['kw'] for w in FW[k]): out.append(kwprop(AUTOKW,1))
    return [q if q[0] else q for q in out]
def auto_from(k):
    out=[q for q in norm(k,'autoonly') if not isautop(q)]
    out.append(('',struct.pack('<B3xB3xH2x',2,0,25)+struct.pack('<III',1,0,0)))
    return out+[kwprop(x) for x in db['KYWD'] if kw(x) in('s_30_Auto','WeaponTypeAutomatic','dn_HasReceiver_Automatic') and x[0]=='fallout4.esm']
SEMIDROP={k for k in db['KYWD'] if kw(k) in('WeaponTypeAutomatic','VATSWeaponLongBurst','s_30_Auto','dn_HasReceiver_Automatic','dn_HasReceiver_Automatic1','dn_HasReceiver_Automatic2')}|{AUTOKW}
_pp=packprop
def packprop2(p,x): return x if p=='' else _pp(p,x)
import build3;build3.packprop=packprop2
quick=('',struct.pack('<B3xB3xH2x',1,0,4)+struct.pack('<ffI',B93_DELAY,0,0))
def build_all():
    LOG.clear()
    for t in OUTR: OUTR[t].clear()
    LN={}
    nm_=lambda k,m: (O[k]['full'].replace('Reciever','Receiver') if not TIER.search(O[k]['full']) else 'Standard') if m=='one' else mn(k,m)
    # kept
    for k,m in KEEP.items():
        if m=='one' and not TIER.search(O[k]['full']) and k not in CLONE.values(): continue
        OUTR['OMOD'][k]=omod(k,addkw(norm(k,m),m,k),nm_(k,m),md(k,m))
        LN[k]=O[k]['lnam']
    for k,(s_,m) in MAKE.items():
        pl=semi_from(s_) if m=='semi' else auto_from(s_) if m=='autoonly' else addkw(norm(s_,m),m,s_)
        OUTR['OMOD'][k]=omod(k,pl,mn(s_,m),md(s_,m));LN[k]=O[k]['lnam']
    for k,s_ in CLONE.items():
        m=KEEP[s_];ln=O[s_]['lnam'] if O[s_]['lnam'] and O[k]['lnam'] else None
        OUTR['OMOD'][k]=omod(k,addkw(norm(s_,m),m,s_),nm_(s_,m),md(s_,m),ln)
        LOG.append((k,'receiver','became "%s"'%nm_(s_,m)))
    for k,(m,_) in SOFT.items():
        a=isauto(k) or (modes_of(k)=='auto' and m!='one')
        t=(TIER.search(O[k]['full']) or a and k not in used and re.search('automatic',O[k]['full'],re.I)) and k not in CONV
        if a and m=='semi': m2='semi'
        else: m2=m
        pl=props(k)
        if a and m2=='semi': pl=semi_from(k);a=False;t=True
        if t: pl=[q for q in pl if pid(q[1]) not in (ST|(set() if a else HANDLE))]
        if a: pl=addkw(pl,m2,k)
        if t or (a and m2 in KWS): OUTR['OMOD'][k]=omod(k,pl,((mn(k,m2) if m2 in MN else 'Standard') if t else None),(md(k,m2) if t else None))
        LOG.append((k,'conversion' if k in CONV else 'receiver','no longer offered'+(', became "%s"'%MN.get(m2,'Standard') if t else ', unchanged on guns that have it')))
    # new records
    for s_,m,i in newrec:
        pl=semi_from(s_) if m=='semi' else addkw(norm(s_,m) if isauto(s_) or all(baseauto(w) for w in FW[s_]) else auto_from(s_),m,s_)
        if (s_,m)==(B93,'semi'): pl=pl+[quick]
        tag={'semi':'Semi','auto':'SelectFullAuto','burst':'SelectBurst'}[m]+'_%03X'%i
        me=(NAME.lower(),i);l=O[s_]['lnam'];ml=(NAME.lower(),i+1) if l else None
        OUTR['OMOD'][me]=omod(s_,pl,mn(s_,m),md(s_,m),ml,'IronMan_Receiver_'+tag)
        if l: OUTR['MISC'][ml]=misc(l,mname(s_,l,m),'IronMan_Loose_Receiver_'+tag)
        src=next((c for x in [s_]+[k for k,v in CLONE.items() if v==s_] for c,_ in C[x]),None)
        if ('new',i) in choice and src: OUTR['COBJ'][(NAME.lower(),i+2)]=cobj(src,me,'IronMan_co_Receiver_'+tag)
        elif ('new',i) in choice: print('no recipe source',O[s_]['ed'])
    # auto parts that are not receivers, and unique receivers
    for k in (SF|A):
        if k not in FW or k in OUTR['OMOD'] : continue
        if k in SF and (not isreg(k) or protected(k) or k in KEEP) :
            u=set().union(*[want(w) or set() for w in FW[k]]);m='both' if {'auto','burst'}<=u else 'burst' if 'burst' in u else 'auto'
            if not isauto(k) and not all(baseauto(w) for w in FW[k]): print('SF part without auto',O[k]['ed']);continue
            OUTR['OMOD'][k]=omod(k,addkw(props(k),m,k))
    # the Spitfire SCAMP is full auto by itself; its own unique part carries the switch
    k=[k for k in O if O[k]['ed']=='00Dakmod_Legendary_Weapon_ScampSpitfire'][0]
    OUTR['OMOD'][k]=omod(k,addkw(props(k),'auto',k))
    # The Auto-9 burst through the 93R's single-shot animation. That one fires a single round now (animations/fix.py), so
    # its receiver gets the burst of Select Fire.
    k=('cwraffica.esp',0xee2)
    OUTR['OMOD'][k]=omod(k,addkw(auto_from(k),'burst',k)+[quick],mn(k,'burst'),md(k,'burst'))
    # So do the 93R's own, and its standard receiver was semi.
    for k in [B93]+[k for k,s_ in CLONE.items() if s_==B93]:
        OUTR['OMOD'][k]=omod(k,addkw(auto_from(B93),'burst',B93)+[quick],mn(B93,'burst'),md(B93,'burst'))
    for k in IDLE:
        OUTR['OMOD'][k]=omod(k,[],'Standard',MD['one'])
    k=('combinedarmsnv.esp',0xf9e)     # the automatic keyword for perks came from the other slot
    OUTR['OMOD'][k]=omod(k,addkw(norm(k,'auto'),'auto',k)+[kwprop(('fallout4.esm',303266))],MN['auto'],MD['auto'])
    # recipes
    retire={}
    for k in FW:
        c=cat(k)
        if c=='receiver':
            if k in choice or k in CRANK: continue
            if k in LEFTP and not C[k]: continue
            retire[k]='conversion' if rconv(k) else 'receiver'
        elif c in('paint','charm','reticle','dial','perk') and k not in CONV: retire[k]=c
        elif k in CONV or k in MIXR:
            if ammo_of(k) in SLUGS: continue
            if 'Cazador' in O[k]['apn'] or O[k]['apn'] in KEEPAMMO: continue
            retire[k]='conversion'
        elif c=='ammo':
            if SHELL.search(O[k]['full']): continue
            retire[k]='ammo'
    for g,v in groups().items():
        v=[k for k in v if k not in retire]
        if len(v)<2: continue
        b=min(v,key=lambda k:(-len(defuse[k]),-len(used[k]),0 if re.search('black',O[k]['full'],re.I) else 1 if not CX.search(O[k]['full']) else 2,O[k]['full']))
        for k in v:
            if k!=b: retire[k]='color'
    # Whalegun rounds: ammo as weapon mods (ALE-323). The builds that name depleted uranium are in WeaponBalance and
    # IronManGunNames: see whalegun_rounds.py.
    for k,o in O.items():
        if k[0]=='t6m_whalegun.esp' and '20mmAC' in (o['apn'] or ''): retire[k]='ammo'
    for k,c in retire.items():
        for r,_ in C[k]: OUTR['COBJ'][r]=cobj(r)
        if not any(x[0]==k for x in LOG): LOG.append((k,c,'no longer offered' if C[k] else 'had no recipe'))
    # one recipe for each offered receiver
    DONOR=set()
    for k in sorted((k for k in choice if k[0]!='new')):
        if isinstance(k,tuple) and k[0]=='new': continue
        if C[k]:
            for r,_ in C[k][1:]: OUTR['COBJ'][r]=cobj(r)
        else:
            src=KEEP.get(k) and [c for x,v in CLONE.items() if v==k for c,_ in C[x]] or []
            if not src: src=[c for x in FIT[next(iter(FW[k]))] if O[x]['ap']==O[k]['ap'] and x not in choice for c,_ in C[x]]
            src=[r for r in src if r not in DONOR]  # a recipe can only be handed to one receiver
            if src: DONOR.add(src[0]);OUTR['COBJ'][src[0]]=cobj(src[0],k)
            else:
                NOREC.append(k)
                sib=[c for w in FW[k] for x in FIT[w] if O[x]['ap']==O[k]['ap'] and x in choice for c,_ in C[x][:1]] or TEMPLATE
                i=fid('recipe',k[0],k[1],'')
                OUTR['COBJ'][(NAME.lower(),i)]=cobj(sib[0],k,'IronMan_co_Receiver_%03X'%i)
        l=O[k]['lnam']
        if l and l in db['MISC']: OUTR['MISC'][l]=misc(l,mname(k,l,typ[k]))
    single(retire)
    variants()
    give()
    anchor(retire,DONOR)
    return retire
SINGLE=set()
PMODE={}
MODE_OF={('semi',):'one',('auto','semi'):'auto',('burst','semi'):'burst',('auto','burst','semi'):'both',('auto',):'autoonly'}
def fire_modes(w): return tuple(sorted(want(w))) if want(w) else None
def single(retire):
    """One receiver per gun (Alex, 2026-12-27): every receiver a gun can carry gives all the gun's modes, and none is
    built, found or returned. The bench has no receiver to choose."""
    SINGLE.clear();PMODE.clear()
    slots={a for (w,a),v in OFFER.items() if len(set(v.values()))>1}|{RECEIVER}
    built=defaultdict(Counter);fits=defaultdict(Counter)
    for w in GUNS:
        s=fire_modes(w)
        if not s or 'TestGun' in W[w]['ed']: continue
        for k in FIT[w]: fits[k][s]+=1
        for o in W[w]['ob']:
            for i in set(o['inc']): built[i][s]+=1
    new={(NAME.lower(),i):(s_,m) for s_,m,i in newrec}
    for s_,m,i in newrec: fits[(NAME.lower(),i)]=fits[s_]
    aek=[k for k in fits if k not in new and O[k]['ed'] and any(W[w]['full']=='AEK-973' for w in FW[k]) and typ.get(k)=='autoonly']
    for k in sorted(fits,key=str):
        src=new[k][0] if k in new else k
        if O[src]['ap'] not in slots and not (k in built and 'eceiver' in O[src]['apn']): continue
        if cat(src)!='receiver' or protected(src) or src in CRANK: continue
        if EXAMPLES and not EXAMPLES&set(FW.get(src,())): continue
        s=(built.get(k) or fits[k]).most_common(1)[0][0];m=MODE_OF[s]
        base=src
        if aek and any(W[w]['full']=='AEK-973' for w in FW[src]): base=aek[0];pl=auto_from(base)
        elif m in KWS: pl=norm(src,m) if isauto(src) else auto_from(src)
        elif m=='autoonly': pl=norm(src,m) if isauto(src) else auto_from(src)
        else: pl=semi_from(src) if isauto(src) else props(src)
        pl=[q for q in pl if not sfkw(q)]
        # the G11's burst animation keywords would now apply to every mode; faster bursts wait for select fire
        if src==('g11.esp',0x8e5): pl=[q for q in pl if not any(hasform([q],('g11.esp',i)) for i in (0x80c,0x800) if len(q)==2)]
        if m in KWS: pl=addkw(pl,m,base)
        if src==B93 or CLONE.get(src)==B93 or src==('cwraffica.esp',0xee2): pl=pl+[quick]
        name=mn(base,m) if m in MN else 'Standard'
        edid='IronMan_Receiver_%s_%03X'%(m,k[1]) if k in new else None
        raw,f,d=omod(src,pl,name,md(base,m) if m in MD else None,None,edid) if k in new else omod(k,pl,name,md(base,m) if m in MD else None)
        OUTR['OMOD'][k]=(raw,f,b''.join(sub(t,x) for t,x in subs(d) if t!=b'LNAM'))
        SINGLE.add(k);PMODE[k]=set(s)
    # no receiver is built, or comes as a loose item
    for k in SINGLE:
        for r_,_ in (C[k] if k not in new else []): OUTR['COBJ'][r_]=cobj(r_)
        if k not in new: retire.setdefault(k,'receiver')
    for i in [i for s_,m,i in newrec if (NAME.lower(),i) in SINGLE]: OUTR['COBJ'].pop((NAME.lower(),i+2),None)
    choice.difference_update(SINGLE)
    choice.difference_update({('new',i) for s_,m,i in newrec if (NAME.lower(),i) in SINGLE})
# Uniques whose one variant part stands where the receiver would
VARIANT=('mod_MP7A2_Receiver_LW',)
def variants():
    """A gun with a fire-mode table entry whose build has no receiver of ours, only a variant part: that part sets the modes."""
    for k in O:
        if EXAMPLES and not EXAMPLES&set(FW.get(k,())): continue
        if k in SINGLE or not (O[k]['ed'] in VARIANT or O[k]['full']=='[Variant] NV4'): continue
        ws=[w for w in GUNS if fire_modes(w) and any(k in o['inc'] for o in W[w]['ob'])]
        if not ws: continue
        s=fire_modes(ws[0]);m=MODE_OF[s];assert all(fire_modes(w)==s for w in ws),ws
        if m=='one': continue
        pl=norm(k,m) if isauto(k) else auto_from(k) if m!='burst' else auto_from(k)
        pl=[q for q in pl if not sfkw(q)]
        if m in KWS: pl=addkw(pl,m,k)
        # keep everything else the variant does
        keep=[q for q in props(k) if pid(q[1]) not in {pid(x[1]) for x in pl if len(x)==2} and not sfkw(q)]
        raw,f,d=omod(k,keep+[q for q in pl if len(q)==3 or pid(q[1])==25 or q not in keep],O[k]['full'],None)
        OUTR['OMOD'][k]=(raw,f,d);PMODE[k]=set(s)
GIVEN={}
def give():
    """A gun whose build names no receiver would fire as its record says. Its build gets the standard receiver that has
    the gun's modes."""
    GIVEN.clear()
    inbuild=Counter((w2,i) for w2 in GUNS for o in W[w2]['ob'] for i in set(o['inc']))
    for w in sorted(GUNS,key=str):
        s=fire_modes(w)
        if not s or 'TestGun' in W[w]['ed'] or EXAMPLES and w not in EXAMPLES: continue
        base={'auto'} if W[w]['flags']&0x8000 else {'semi'}
        def parts(i): return [i]+[j for x in O[i]['inc'] for j in parts(x)] if i in O else [i]   # a random set of parts counts
        if set(s)==base or any(j in PMODE for o in W[w]['ob'] for i in o['inc'] for j in parts(i)): continue
        c=[k for k in FIT[w] if k in SINGLE and k in O and O[k]['ap']==RECEIVER and PMODE[k]==set(s)]
        if RECEIVER not in W[w]['slots'] or not c: print('no receiver to give',W[w]['ed'],s);continue
        k=min(c,key=lambda k:('tandard' not in O[k]['full'],-sum(n for (w2,i),n in inbuild.items() if i==k),k))
        GIVEN[w]=k;OUTR['WEAP'][w]=weap(w,k)
def weap(w,part):
    p,raw,dd,f=db['WEAP'][w][-1]
    assert not info[p][1]&0x80,p
    u=lambda b,o=0:struct.unpack_from('<I',b,o)[0]
    mv=lambda v:R(key(p,v)) if v else 0
    one={b'PTRN',b'ETYP',b'BIDS',b'BAMT',b'YNAM',b'ZNAM',b'INRD',b'NNAM',b'INAM',b'LNAM',b'WAMD',b'WZMD'}
    out=b''
    for t,b in subs(dd):
        if t in one: assert len(b)==4,t;b=struct.pack('<I',mv(u(b)))
        elif t in(b'KWDA',b'APPR'): b=b''.join(struct.pack('<I',mv(u(b,i))) for i in range(0,len(b),4))
        elif t==b'DAMA': b=b''.join(struct.pack('<II',mv(u(b,i)),u(b,i+4)) for i in range(0,len(b),8))
        elif t==b'OBTS':
            b=bytearray(b);inc,pr=struct.unpack_from('<II',b);assert pr==0
            at=16+4*b[15]+2;assert len(b)==at+7*inc,(W[w]['ed'],len(b),at,inc)
            for i in [16+4*i for i in range(b[15])]+[at+7*i for i in range(inc)]: struct.pack_into('<I',b,i,mv(u(b,i)))
            struct.pack_into('<I',b,0,inc+1);b=bytes(b)+struct.pack('<I',R(part))+b'\0\0\1'
        elif t in(b'DNAM',b'FNAM',b'CRDT'):
            b=bytearray(b)
            for i in {b'DNAM':(0,40,44,73,77,81,85,89,93,97,101),b'FNAM':(29,),b'CRDT':(8,)}[t]: struct.pack_into('<I',b,i,mv(u(b,i)))
            b=bytes(b)
        else: assert t in(b'EDID',b'OBND',b'FULL',b'MODL',b'MODT',b'MODC',b'MODF',b'DESC',b'OBTE',b'OBTF',b'STOP',b'KSIZ',b'MASE'),(W[w]['ed'],t)
        out+=sub(t,b)
    return raw,f,out
def sfkw(q):
    f={('selectfire.esp',i) for i in [0x802,0x803]+list(range(0x810,0x820))}
    if len(q)==3: return q[2] in f
    return any(hasform([q],x) for x in f)
ANCHOR={}
RECEIVER=('fallout4.esm',0x24004)
def anchor(retire,donor):
    """The bench leaves out a gun that has no craftable part in its own slots (seen on the Remington 870). Where removing
    recipes did that, the plain part the gun already carries keeps one."""
    ANCHOR.clear()
    def made(k): return k in choice or k in ANCHOR or any(r not in OUTR['COBJ'] for r,_ in C[k])
    def own(w): return [k for k in FIT[w] if O[k]['ap'] in W[w]['slots']]
    for w in sorted(GUNS,key=lambda w:(uniq(w),W[w]['ed'])):
        roots=own(w)
        if not any(C[k] for k in roots) or any(made(k) for k in roots): continue
        on=[(not o['default'],i) for o in W[w]['ob'] for i in o['inc'] if i in roots]
        if not on: on=[(True,k) for k in roots if C[k] and O[k]['ap']==RECEIVER and 'tandard' in O[k]['full']]
        def rank(t):
            d,k=t;f=O[k]['full']
            return (O[k]['ap']!=RECEIVER,k in CONV,bool(TIER.search(f)),'tandard' not in f,d,not C[k],k)
        if not on: print('no part of its own to keep',W[w]['ed']);continue
        k=min(on,key=rank)[1];k=CLONE.get(k,k) if CLONE.get(k,k) in roots else k
        free=[r for r,_ in C[k] if r not in donor]
        if free: OUTR['COBJ'].pop(free[0],None)
        else:
            sib=[c for x in roots for c,_ in C[x]]
            i=fid('recipe',k[0],k[1],'')
            OUTR['COBJ'][(NAME.lower(),i)]=cobj(sib[0],k,'IronMan_co_Receiver_%03X'%i)
        ANCHOR[k]=w
        if k not in SINGLE: retire.pop(k,None)
def unlist(retire):
    """A removed part gives up its loose item. The bench lists every part that shares a loose item the player holds, so a
    removed one came back that way. It stays on guns that carry it, and nothing is returned when it is taken off."""
    def now(k):     # a clone was given the loose item of the part it now equals
        l=O[k]['lnam'];s_=CLONE.get(k)
        return O[s_]['lnam'] if s_ and l and O[s_]['lnam'] else l
    share=Counter(now(k) for k in O if now(k))
    gone=[]
    for k in sorted(((set(retire)|set(CLONE)|set(SOFT))-set(ANCHOR)-SINGLE)):
        l=now(k)
        if not l or k in CRANK or k in choice or not (C[k] or share[l]>1): continue
        raw,f,d=OUTR['OMOD'][k] if k in OUTR['OMOD'] else omod(k,props(k))
        OUTR['OMOD'][k]=(raw,f,b''.join(sub(t,x) for t,x in subs(d) if t!=b'LNAM'))
        gone.append(k)
    return gone
def mname(k,l,m):
    p,raw,dd,f=db['MISC'][l][-1];o=txt(p,first(dd).get('FULL'));f=O[k]['full']
    ws=sorted(FW[k],key=lambda w:(uniq(w),W[w]['ed']));g=W[ws[0]]['full']
    if o.lower().endswith(f.lower()) and len(o)>len(f)+2 and '[' not in o: g=o[:-len(f)].strip(' -:')
    return g+' Receiver - '+mn(k,m)
SHELL=rx(r'slug|buckshot|standard')
KEEPAMMO={'ap_EG7_Mag'}
MIXR={k for k in MIX if not nonu(k) or all(NAT[w]!=ammo_of(k) for w in FW[k] if not uniq(w))}|{k for k in MIX if 'aliber' in O[k]['apn']}|{k for k in MIX if 'Ammo Kit' in O[k]['full']}
LEFTP=set().union(*[c for a,c,g,_ in LEFT]) if LEFT else set()
NOREC=[]
TEMPLATE=[k for k in db['COBJ'] if ed('COBJ',k)=='co_mod_MK16_Receiver_Automatic1']
def rconv(k):
    # a receiver that leaves the gun's own round in place on a gun whose standard receivers change it
    return k in CONV or not ammo_of(k) and all(wammo(w)!=NAT[w] and any(ammo_of(x)==NAT[w] and O[x]['ap']==O[k]['ap'] for x in FIT[w]) for w in FW[k])
def lists(retire):
    drop=0;emp=[]
    byl=defaultdict(set)
    for k in retire:
        l=O[k]['lnam']
        if l:byl[l].add(k)
    shared={O[k]['lnam'] for k in FW if k not in retire and O[k]['lnam']}
    for L,v in db['LVLI'].items():
        p,raw,dd,f=v[-1];s_=subs(dd)
        if not any(t==b'LVLO' and (lambda l:l in byl and l not in shared)(key(p,struct.unpack_from('<I',x,4)[0])) for t,x in s_): continue
        out=[];n=0;ch=False;seen=set();skip=False
        for t,x in s_:
            if t==b'LVLO':
                l=key(p,struct.unpack_from('<I',x,4)[0]);skip=False
                if l in byl and l not in shared:
                    ch=True;drop+=1;rep=None
                    for k in byl[l]:
                        t_=CLONE.get(k)
                        if t_ and t_ in choice and O[t_]['lnam']: rep=O[t_]['lnam']
                    if rep and rep not in seen: seen.add(rep);x=x[:4]+P4(rep)+x[8:];out.append((t,x));n+=1
                    else: skip=True
                    continue
                n+=1;x=x[:4]+m4(p,x[4:8])+x[8:]
            elif t==b'COED':
                if skip: continue
                x=m4(p,x[:4])+x[4:] 
                if x[4:8]!=b'\0\0\0\0': coed.append(L)
            elif t==b'LLKC': x=pairs(p,x)
            elif t in(b'LVLG',b'LVSG'): x=m4(p,x)
            elif t==b'ONAM': x=rawtext(p,x)+b'\0'
            out.append((t,x))
        if ch:
            out=[(t,bytes([n]) if t==b'LLCT' else x) for t,x in out if not(t==b'LLCT' and n==0)]
            if n==0: emp.append(ed('LVLI',L))
            OUTR['LVLI'][L]=(raw,f,b''.join(sub(t,x) for t,x in out))
    for i in PIPELISTS:
        L=('fallout4.esm',i);p,raw,dd,f=db['LVLI'][L][-1]
        d=OUTR['LVLI'][L][2] if L in OUTR['LVLI'] else dd
        OUTR['LVLI'][L]=(raw,f,b''.join(sub(t,rawtext(p,x)+b'\0' if t==b'ONAM' and L not in OUTR['LVLI'] else x) for t,x in subs(d) if t not in(b'LLCT',b'LVLO',b'COED')))
    return drop,emp
# Loose pipe gun parts: all three pipe guns are cut, so these lists hand out parts no gun takes.
PIPELISTS=(0x1A311,0x1A312,0x192E5D,0x192E5E)
coed=[]
def write(path):
    ordr=[p for p in ORD if p in REFS and p!=NAME.lower()];miss=REFS-set(ordr)-{NAME.lower()};assert not miss,miss
    R.ix={p:i for i,p in enumerate(ordr)};R.ix[NAME.lower()]=len(ordr)
    rt=build_all();lists(rt);unlist(rt)
    body=b'';n=0
    for t in('MISC','OMOD','WEAP','LVLI','COBJ'):
        b=b''
        for k in sorted(OUTR[t],key=lambda k:(R.ix[k[0]],k[1])):
            raw,f,d=OUTR[t][k];b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:24]+d;n+=1
        if b: body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b
    h=sub('HEDR',struct.pack('<fII',1.0,n+4,max(IDS.values())+16))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'One receiver per fire mode; camos, charms, reticles, dials, perk/ammo parts, color duplicates and caliber conversions leave the workbench and loot.\0')
    for p in ordr: h+=sub('MAST',DISP[p].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body)
    return ordr
if __name__=='__main__':
    rt=build_all();NOREC.clear();d=lists(rt);gone=unlist(rt)
    REFS.add('fallout4.esm')
    for t in OUTR: REFS.update(k[0] for k in OUTR[t])
    o=write('IronManAttachments.esp')
    print('masters',len(o),'size',os.path.getsize('IronManAttachments.esp'),{t:len(v) for t,v in OUTR.items()},'list entries',d)
    print('gave up their loose item',len(gone))
    print('retired',Counter(rt.values()),'with recipe',Counter(c for k,c in rt.items() if C[k]));print('choices',Counter(cand[k] if k in cand else 'new' for k in choice),'NOREC',[O[k]['ed'] for k in NOREC],'coed',len(coed))
    json.dump(sorted([list(k),v] for k,v in IDS.items()),open('ids.json','w'))
    json.dump(sorted([list(k),m] for k,m in {**typ,**ROLES}.items()),open('roles.json','w'))
    pickle.dump((rt,LOG,choice,typ,newrec,dict(OUTR['COBJ'])and None),open('final.pkl','wb'))
