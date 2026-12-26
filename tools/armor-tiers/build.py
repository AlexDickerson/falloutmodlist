"""Build IronManArmorTiers.esp: every armor rating set to a tier. See README.md.

usage: PLUGINS=<folder> python3 build.py <output folder>
"""
import csv
import sys
from formids import forms
from rules import *

NAME='IronManArmorTiers.esp'
# What an attachment adds, by editor ID. Every other rating on an attachment becomes 0.
ADDS=[(re.compile(p,re.I),v) for p,v in [
    (r'mod_armor_(combat|leather|raidermod|metal|synth|riot|enforcer)_(torso|arm|leg|helmet)_size_c$',20),
    (r'omod_g_survivalist_size_c$',20),
    (r'mod_armor_(combat|leather|raidermod|metal|synth|riot|enforcer)_(torso|arm|leg|helmet)_size_b$',10),
    (r'omod_g_survivalist_size_b$',10),
    (r'mod_armor_(kevlar|tactical)_size2_tgc$',20),(r'mod_armor_(kevlarh|tacticalh)_size3_tgc$',20),
    (r'mod_armor_kevlar_size3_tgc$',40),(r'mod_armor_tactical_size1_tgc$',-20),
    (r'mod_armor_stealthsuit_variant_(armoured|stealthsuit)$',30),
    (r'mod_armor_stealthsuit_variant_',10),(r'mod_stealthsuit_addon_standard_armoured$',20),
    (r'mod_armor_railroad_clothingarmor\d$|mod_odst_specialweave_([123]|smart)$',10),
    (r'omod_pmc_outfit_vest_with|omod_others_hazmat_suit_armored$',30),
    (r'mod_armordog_combath?_light_tgc$',10),(r'mod_armordog_combath?_medium_tgc$',30),
    (r'mod_armordog_combath?_heavy_tgc$',50),
    (r'unoc_militaryarmorlight$',10),(r'unoc_militaryarmor(medium|heavy|deflect|deeppocketed)$',20)]]
MEDIUM=re.compile(r'_size_b$',re.I)
# Creature gear sits on top of the creature's own armor (creatures.tsv).
CREATURE=[(re.compile(p,re.I),v) for p,v in [
    (r'skinsynthgen1|synthgen1head',10),(r'eriksonoutfit|armorsupermutant_gunner',20),
    (r'supermutantarmor[0-3]',10),(r'armordog_combat',10),(r'k9vest',30),(r'crossarmo_bsj_outfit',30)]]
TEXT={'FULL':'strings','DESC':'dlstrings'}

def added(m):
    e=edid(m)
    return next((v for p,v in ADDS if p.search(e)),0)
def has_rating(raw_props): return any(q[0]==RATING for q in raw_props)

def table(p,kind):
    if not hasattr(p,'tables'): p.tables={}
    if kind not in p.tables:
        path=SD+p.name.rsplit('.',1)[0]+'_en.'+kind
        p.tables[kind]=esp.string_table(open(path,'rb').read(),kind!='strings')
    return p.tables[kind]

def set_props(x,at,n,value):
    """Rating properties inside a property list become 'add <value>'."""
    x=bytearray(x)
    for i in range(n):
        o=at+24*i
        if struct.unpack_from('<H',x,o+8)[0]==RATING:
            assert x[o] in(0,1)
            x[o+4]=2
            struct.pack_into('<f' if x[o]==1 else '<i',x,o+12,value)
            struct.pack_into('<f' if x[o]==1 else '<i',x,o+16,0)
    return bytes(x)

# ---- decide
edits={}; rows=[]
for k in by['OMOD']:
    if not isarm(k) or k[0] in OURS: continue
    a=attach(k)
    if has_rating(a[2]):
        old=[(how,x) for p,how,x,_,_ in a[2] if p==RATING]; v=added(k)
        if old!=[(2,v)]:
            edits[k]=('OMOD',v)
            rows.append(['attachment',pl(k).display,k,edid(k),full(k),'',old[0][1],v,'','' if v else 'no longer adds armor'])
in_outfit=set()       # body pieces that an outfit wears together with loose pieces
def flat(k,seen=()):
    if k not in rec or k in seen: return set()
    if rec[k][0]=='ARMO': return {k}
    if rec[k][0]!='LVLI': return set()
    return set().union(*[flat(pl(k).key(u32(v,4)),seen+(k,)) for v in G(k,'LVLO')]) if G(k,'LVLO') else set()
for o in by['OTFT']:
    its=[flat(i) for i in keys(o,'INAM')]
    for i,a in enumerate(its):
        for x in a:
            if 33 in slots(x) and any(slots(y)&(LIMB-slots(x)) for j,b in enumerate(its) if j!=i for y in b): in_outfit.add(x)
problems=[]
for k in by['ARMO']:
    if k[0] in OURS: continue
    race=set(keys(k,'RNAM')); old,was=rate(k),default(k); s=ns=slots(k)
    if race&HUM: t,ns,why=classify(k)
    else: t=next((v for p,v in CREATURE if p.search(edid(k))),0); why='creature gear'
    if k in in_outfit or 'chinesestealthsuit' in edid(k).lower(): ns=s
    c=sorted(combos(k),key=lambda c:not c[0]); mods=c[0][1] if c else []
    def total(m,seen=()):
        if m in seen or m not in rec or rec[m][0]!='OMOD': return 0
        a=attach(m); inc=a[1][:1] if rec[m][2]&0x80 else a[1]
        return sum(added(m) for p in a[2] if p[0]==RATING)+sum(total(i,seen+(m,)) for i in inc)
    if any(MEDIUM.search(edid(m)) for m in mods): t+=10      # its class counts for the light size, and it comes as medium
    plus=sum(total(m) for m in mods); base=t-plus
    if base<0: problems.append((k,edid(k),t,plus)); base=0
    direct=any(has_rating(p) for _,_,p in c)
    if base!=old or ns!=s or direct:
        edits[k]=('ARMO',base,ns)
    if was or old or t:
        rows.append(['armor',pl(k).display,k,edid(k),full(k),group(s) or 'accessory',round(was),t,
                     '' if ns==s else 'blocks loose plates',why])
assert not problems,problems

# ---- write
used={'fallout4.esm'}; made=[]; empty=[]
for k,e in edits.items():
    sig=e[0]; p=pl(k); out=[]
    assert rec[k][0]==sig
    for s,x in S(k):
        if p.localized and s in TEXT:
            n=u32(x); x=(table(p,TEXT[s]).get(n,'') if n else '').encode('cp1252')+b'\0'
            if n and len(x)==1: empty.append((k,edid(k),s,n))
        if sig=='ARMO' and s=='FNAM': x=struct.pack('<H',e[1])+x[2:]
        if sig=='ARMO' and s=='BOD2': x=struct.pack('<I',sum(1<<i-30 for i in e[2]))+x[4:]
        if s=='OBTS':
            ni,np=struct.unpack_from('<II',x); x=set_props(x,18+4*x[15]+7*ni,np,0)
        if sig=='OMOD' and s=='DATA':
            ni,np=struct.unpack_from('<II',x); x=set_props(x,28+4*u32(x,20)+7*ni,np,e[1])
        ids=[]
        for o in forms(sig,s,x):
            f=u32(x,o)
            if f and f!=0xFFFFFFFF:
                r=p.key(f); used.add(r[0]); ids.append((o,r))
        out.append([s,x,ids])
    if sig=='ARMO' and not G(k,'FNAM'): assert e[1]==0
    used.add(k[0]); made.append((sig,k,out))
masters=[q for q in ps if q.name in used]; missing=used-{q.name for q in masters}
assert not missing,missing
index={q.name:i for i,q in enumerate(masters)}
fid=lambda r:index[r[0]]<<24|r[1]
def field(s,x):
    assert len(x)<65536
    return s.encode('latin1')+struct.pack('<H',len(x))+x
groups={}
for sig,k,out in made:
    body=b''
    for s,x,ids in out:
        x=bytearray(x)
        for o,r in ids: struct.pack_into('<I',x,o,fid(r))
        body+=field(s,bytes(x))
    _,p,fl,o,z=rec[k]; head=p.buf[o-24:o]
    groups.setdefault(sig,[]).append((fid(k),sig.encode()+struct.pack('<III',len(body),fl&~0x40000,fid(k))+head[16:]+body))
blob=b''; count=0
for sig in('ARMO','OMOD'):
    r=b''.join(x for _,x in sorted(groups[sig])); count+=len(groups[sig])+1
    blob+=b'GRUP'+struct.pack('<I4siII',24+len(r),sig.encode(),0,0,0)+r
h=field('HEDR',struct.pack('<fII',1.0,count,0x800))+field('CNAM',b'AlexDickerson\0')
h+=b''.join(field('MAST',q.display.encode('cp1252')+b'\0')+field('DATA',bytes(8)) for q in masters)
blob=b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+blob
os.makedirs(sys.argv[1],exist_ok=True)
open(os.path.join(sys.argv[1],NAME),'wb').write(blob)
with open(os.path.join(sys.argv[1],'armor-tiers.csv'),'w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f); w.writerow(['kind','changed last by','form','editor id','name','covers','armor before','armor now','slots','reason'])
    for r in rows: r[2]='%s:%06X'%r[2]; w.writerow(r)
import hashlib
print(NAME,len(blob),hashlib.md5(blob).hexdigest(),{s:len(g) for s,g in groups.items()},len(masters),'masters')
print('no text found:',empty[:20],len(empty))
last=max(order[pl(k).name] for k in edits); print('must load after',ps[last].display)
