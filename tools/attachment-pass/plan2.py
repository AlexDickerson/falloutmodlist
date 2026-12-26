from plan1 import *
ST={2,3,6,7,8,10,29,30,79,83,90,94,65}
HANDLE={33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,66}
TIER=rx(r'harden|advanced|powerful|calibrat|light ?(frame|piercing|weight)|heavy ?frame|^\W*(receiver\W*)?(light|heavy)\W*(receiver)?$|hair|rapid|pierc|penetrat|tuned|optimi|superior|enhanced|tweaked|better|improved|upgrade|special|elite|maximi|boosted|overcharg|exciter|agitator|gamma|beta wave|worn|weather|machining|durab|trials|parts kit|part kit|expertly|refined|restored|condition|recharge|capacitor')
isreg=lambda k: cat(k)=='receiver'
uniq=lambda w: W[w]['ed'].startswith(('[Unique]','[Legendary'))
def protected(k):
    o=O[k]
    if o['ed'].startswith('00CWmod_Auto9_Firemode') or o['ed']=='mod_GIAT_FAMAS_Receiver_Special_APAV40': return True
    if any(q[2]==28 for q in o['pr']) or o['inc'] or 'motor' in o['full'].lower(): return True
    if ammo_of(k) and used[k] and all(uniq(w) for w in used[k]): return True
    if not C[k] and not TIER.search(o['full']) and all(uniq(w) for w in FW[k]): return True
    return False
baseauto=lambda w: bool(W[w]['flags']&0x8000)
def modes_of(k):
    a=isauto(k)
    if a is not None: return 'auto' if a else 'semi'
    b=Counter(baseauto(w) for w in FW[k]);return 'auto' if b[True]>b[False] else 'semi'
def want(w):
    if w in MODE: return MODE[w][0]
    return None
slots=defaultdict(set)
for k in FW:
    if isreg(k): slots[O[k]['ap']].add(k)
comps=[]
for a,ks in slots.items():
    left=set(ks)
    while left:
        k=left.pop();c={k};gs=set(FW[k]);ch=True
        while ch:
            ch=False
            for x in list(left):
                if FW[x]&gs: c.add(x);left.discard(x);gs|=FW[x];ch=True
        comps.append((a,c,gs))
LVL=lambda k: O[k]['lnam'] and any(t=='LVLI' for t,_ in LV[O[k]['lnam']])
defuse=defaultdict(set)
for w in GUNS:
    for d,inc,_,_ in builds(w):
        if d:
            for k in expand(inc): defuse[k].add(w)
VIS={67,70,71,72}
def looks(k):
    # what ties a part to its own model and animations; never taken from another part
    return (O[k]['model'],frozenset(O[k]['slots']),frozenset((pid_(q[0]),q[1]) for q in vis(k)))
def vis(k):
    out=[]
    for x in O[k]['r']['pr']:
        i=struct.unpack_from('<H',x,8)[0]
        if i in VIS: out.append(((i,),x[12:20]))
        elif i==31:
            n=kw(key(O[k]['p'],struct.unpack_from('<I',x,12)[0]))
            if n.lower().startswith(('anims','g11_anims')) and 'obsolete' not in n.lower(): out.append(((i,),n))
    return out
pid_=lambda t:t[0]
SPECIALKW=('legendary','featureditem','unscrappable')
def marked(k): return any(z in kw(key(O[k]['p'],struct.unpack_from('<I',x,12)[0])).lower() for x in O[k]['r']['pr'] if struct.unpack_from('<H',x,8)[0]==31 for z in SPECIALKW)
def score(k,need):
    f=O[k]['full'].lower();e=O[k]['ed'].lower()
    s=3*len(FW[k]&need)
    if re.search('standard|default|_null',f+e): s+=6
    if re.fullmatch(r'\W*(receiver\W*)?(standard |automatic|semi|auto)?\W*(receiver)?\W*',f): s+=5
    if TIER.search(f): s-=8
    if FW[k]&need and all((ammo_of(k) or wammo(w))!=NAT[w] for w in FW[k]&need): s-=20
    if any(not uniq(w) for w in defuse[k]&need): s+=15
    if marked(k): s-=12
    s+=2*len(defuse[k]&need)+bool(C[k])+bool(O[k]['lnam'])
    return s
import json,os
ROLES={tuple(k):m for k,m in json.load(open('roles.json'))} if os.path.exists('roles.json') else {}
KEEP={}      # part -> mode name
CLONE={}     # part -> (source, mode)
SOFT={}      # part -> mode
MAKE={}      # part -> (source, mode)  re-used records
NEW=[]       # (source,mode) needing a new record
LEFT=[]
COMPW={}
MISSING=[]
for a,c,gs in comps:
    P={k for k in c if not protected(k)}
    prot=c-P
    listed=[w for w in gs if want(w)]
    hasauto=any(isauto(k) for k in c)
    wants=set().union(*[want(w) for w in listed]) if listed else ({'semi','auto'} if hasauto else {'one'})
    ms=hasauto or (any(baseauto(w) for w in gs) and len(wants)>1 )
    # a selector slot elsewhere on the same guns sets the mode
    if not ms: wants={'one'}
    native_=[k for k in P if k not in CONV]
    def cover(md):
        need=set(gs);out=[];pool=[k for k in native_ if (modes_of(k)==md and not(md=='semi' and 'burst' in O[k]['full'].lower())) or (md=='one')]
        while pool and need:
            b=max(pool,key=lambda k:(score(k,need) if FW[k]&need else -99,O[k]['ed']))
            if not FW[b]&need: break
            out.append(b);need-=FW[b];pool.remove(b)
        return out
    can={}
    if len(wants)>1 and wants!={'one'} and not any(modes_of(k)=='auto' for k in P if FW[k]) : ms=False;wants={'one'}
    if wants=={'one'}: can['one']=cover('one')
    else:
        can['semi']=cover('semi') if 'semi' in wants else []
        can['auto']=cover('auto') if wants&{'auto','burst'} else []
    if not any(can.values()):
        LEFT.append((a,c,gs,'no canonical'));continue
    full='both' if {'auto','burst'}<=wants else 'burst' if 'burst' in wants else ('auto' if 'semi' in wants else 'autoonly')
    canset=set()
    for m,v in can.items():
        for k in v: KEEP[k]={'one':'one','semi':'semi','auto':full}[m];canset.add(k)
    free=[k for k in P if k not in canset and k not in used and k not in incby and k not in CONV and not LVL(k)]
    def reuse(src,m):
        # the record must fit exactly the guns the source fits
        cand=[k for k in free if FW[k]==FW[src] and looks(k)==looks(src) and O[k]['mk'] and not O[k]['mods']]
        if m=='burst':
            b=[k for k in P if k not in canset and k not in CONV and k not in MAKE and 'burst' in O[k]['full'].lower() and FW[k]>=FW[src]]
            if b: cand=b;free.extend(x for x in b if x not in free)
        cand=[k for k in cand if ROLES.get(k,m)==m and (k in ROLES or m=='semi' or modes_of(k)=='auto')]   # a part never changes its mode between builds: saves and spawned guns hold it
        if cand:
            k=max(cand,key=lambda k:(k in ROLES,bool(C[k])and bool(O[k]['lnam']),modes_of(k)=='auto',O[k]['ed']));free.remove(k);MAKE[k]=(src,m);return
        NEW.append((src,m))
    for k in can.get('auto',[]):
        if full=='both': reuse(k,'auto');reuse(k,'burst')
    if 'semi' in wants and wants!={'semi'}:
        covered=set().union(*[FW[k] for k in can['semi']]) if can['semi'] else set()
        for k in can['auto']:
            if not FW[k]&covered: reuse(k,'semi')
    if 'semi' in wants and wants&{'auto','burst'} and not can['auto']: MISSING.append((a,gs))
    for k in P:
        if k in canset or k in MAKE: continue
        m=modes_of(k) if 'one' not in wants else 'one'
        t=can.get(m) or [x for v in can.values() for x in v]
        sup=[x for x in t if FW[x]>=FW[k]]
        same=[x for x in sup if looks(x)==looks(k)]
        if same: CLONE[k]=max(same,key=lambda x:score(x,FW[k]))
        else: SOFT[k]=(KEEP[t[0]],bool(sup))
    for k in c: COMPW[k]=(wants,full)
# AEK-973: fires its bursts by animation, so no Semi. Its only full auto sat in the 5.45 conversion magazines.
AEK={O[k]['ed']:k for k in FW if k[0]=='[cod]bo6_aeasy.esp'}
KEEP[AEK['[Receiver] Standard Burst Receiver']]='natburst'
CLONE.pop(AEK['[Receiver] Tweaked Burst Receiver']);MAKE[AEK['[Receiver] Tweaked Burst Receiver']]=(AEK['[Receiver] Standard Burst Receiver'],'autoonly')
# Beretta 93R: its parts are all semi. The standard receiver, which every 93R in the world comes with, becomes the burst one
# (a 93R without its burst is just a pistol), and Semi is a new part.
B93=next(k for k in FW if O[k]['ed']=='00CWmod_B93R_Receiver_Standard')
KEEP[B93]='burst';COMPW[B93]=({'semi','burst'},'burst');NEW.append((B93,'semi'))
if __name__=='__main__':
    print('comps',len(comps),'KEEP',Counter(KEEP.values()),'CLONE',len(CLONE),'SOFT',Counter(SOFT.values()),'MAKE',Counter(m for _,m in MAKE.values()),'NEW',Counter(m for _,m in NEW),'LEFT',len(LEFT),'MISSING',len(MISSING))
    prot=[k for k in FW if isreg(k) and protected(k)];print('protected',len(prot),[O[k]['full'] for k in prot][:120])
    print('LEFT',[(kw(a),[O[k]['full'] for k in c][:3]) for a,c,g,_ in LEFT][:50])
    print('NEW',[(O[k]['ed'],m) for k,m in NEW][:50])
    print('MISSING',[(kw(a),[W[w]['full'] for w in g if want(w)][:4]) for a,g in MISSING])
    # several of one mode on a gun
    per=defaultdict(lambda:defaultdict(list))
    for k,m in list(KEEP.items())+[(k,m) for k,(s_,m) in MAKE.items()]:
        for w in FW[k]: per[w,O[k]['ap']][m].append(k)
    dup=[(W[w]['ed'],m,[O[k]['full'] for k in v]) for (w,a),d in per.items() for m,v in d.items() if len(v)>1]
    print('dups',len(dup));
    for d in dup[:60]:print('  ',d)
    print('soft');
    for k,(m,s_) in sorted(SOFT.items(),key=lambda z:O[z[0]]['ed']): print('  ',m,s_,O[k]['ed'],'|',O[k]['full'],'|',modes_of(k),'|craft' if C[k] else '')
