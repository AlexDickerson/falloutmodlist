"""IronManGunNames.esp: the winning record of every gun in guns.tsv, with only its name changed.
guns.tsv columns used: plugin, form id (of the gun) and the last one, the new name."""
import sys,os,pickle,struct,json
WORK=os.environ.get('ATTACHMENT_WORK','/root/w')
sys.path[:0]=[WORK+'/pass',WORK,WORK+'/names']
os.chdir(WORK+'/pass')
import record as B
from record import *
ME='IronManGunNames.esp'
# Test plugins are unticked for a compile, so the main plugin must not copy them or have them as masters.
# Guns they win get a second plugin, which goes in and out with them.
TEST={'geartest.esp','geartestbuilds.esp','geartestoutfits.esp'}
DEV='IronManGunNamesGearTest.esp'
rows=[l.rstrip('\n').split('\t') for l in open(WORK+'/names/guns.tsv',encoding='utf-8')][1:]
want={(r[0],int(r[1],16)):r[-1] for r in rows if r[-1]!=r[3]}
# fields that are one form ID
ONE={b'PTRN',b'ETYP',b'BIDS',b'BAMT',b'YNAM',b'ZNAM',b'INRD',b'NNAM',b'INAM',b'LNAM',b'WAMD',b'WZMD',b'EITM',b'STCP',b'MODS'}
PLAIN={b'EDID',b'OBND',b'MODL',b'MODT',b'MODC',b'MODF',b'MOD4',b'MO4T',b'MO4C',b'MO4F',b'MASE',b'EAMT',b'KSIZ',b'OBTE',b'OBTF',b'STOP'}
# offsets of the form IDs inside DNAM (ammo, skill, resist, 8 sounds), FNAM (projectile) and CRDT (effect)
AT={b'DNAM':(132,[0,40,44,73,77,81,85,89,93,97,101]),b'FNAM':(41,[29]),b'CRDT':(12,[8])}
def at(p,b,offs):
    b=bytearray(b)
    for i in offs: b[i:i+4]=m4(p,bytes(b[i:i+4]))
    return bytes(b)
def vmad(p,b):
    """Scripts with simple properties: only object values hold a form ID."""
    version,form,scripts=struct.unpack_from('<HHH',b);assert form==2,form
    b=bytearray(b);i=6
    def text():
        nonlocal i;i+=2+struct.unpack_from('<H',b,i)[0]
    def value(t):
        nonlocal i
        if t==1: b[i+4:i+8]=m4(p,bytes(b[i+4:i+8]));i+=8
        elif t==2: text()
        elif t in(3,4): i+=4
        elif t==5: i+=1
        elif t==7:      # a struct: named members
            n=struct.unpack_from('<I',b,i)[0];i+=4
            for _ in range(n):
                text();m=b[i];i+=2;value(m)
        elif t in(11,12,13,14,15,17):
            n=struct.unpack_from('<I',b,i)[0];i+=4
            for _ in range(n): value(t-10)
        else: raise Exception(('VMAD type',t))
    for _ in range(scripts):
        text();i+=1;props=struct.unpack_from('<H',b,i)[0];i+=2
        for _ in range(props):
            text();t=b[i];i+=2;value(t)
    assert i==len(b),('VMAD has more than scripts',i,len(b))
    return bytes(b)
def obts(p,b):
    inc,pr=struct.unpack_from('<II',b);nk=b[15];o=16+4*nk+2
    offs=[16+4*i for i in range(nk)]+[o+7*i for i in range(inc)]
    at_=o+7*inc;assert len(b)==at_+24*pr,('OBTS size',len(b),inc,pr)
    out=at(p,b,offs)[:at_]
    for i in range(pr): out+=packprop(p,b[at_+24*i:at_+24*i+24])
    return out
def gun(k,name,rec):
    p,raw,dd,f=rec;out=b'';named=False;combos=False
    for t,x in subs(dd):
        if t==b'OBTE': combos=True
        if t==b'FULL':
            if not combos and not named: x=name.encode('cp1252')+b'\0';named=True
            else: x=rawtext(p,x)+b'\0'
        elif t==b'DESC': x=rawtext(p,x)+b'\0'
        elif t in ONE: assert len(x)==4,(t,k);x=m4(p,x)
        elif t in(b'KWDA',b'APPR'): x=arr(p,x)
        elif t==b'DAMA': x=pairs(p,x)
        elif t==b'OBTS': x=obts(p,x)
        elif t==b'VMAD': x=vmad(p,x)
        elif t in AT: assert len(x)==AT[t][0],(t,len(x),k);x=at(p,x,AT[t][1])
        else: assert t in PLAIN,(t,k)
        out+=sub(t,x)
    assert named,('no name',k)
    return raw,f,out
def current(rec):
    """The record's own name. Some robot weapons have none, only combination names: they are left alone."""
    p,raw,dd,f=rec
    for t,x in subs(dd):
        if t==b'OBTE': return None
        if t==b'FULL': return rawtext(p,x).decode('cp1252','replace')
have=[k for k in want if k in db['WEAP']]
missing=[k for k in want if k not in db['WEAP']]
def write(me,picked,about):
    """picked: gun -> the record to copy."""
    def run(): return {k:gun(k,want[k],r) for k,r in picked.items() if current(r) not in(None,want[k])}
    B.REFS.clear();B.R.ix=None
    keys=list(run())
    rank={p:i for i,p in enumerate(info)}
    need=sorted(B.REFS|{k[0] for k in keys},key=lambda p:rank[p]);assert len(need)<=253,len(need)
    B.R.ix={p:i for i,p in enumerate(need)}
    o=run();b=b''
    for k in sorted(o,key=lambda k:(B.R.ix[k[0]],k[1])):
        raw,f,d=o[k];b+=b'WEAP'+struct.pack('<III',len(d),f&~0x40000,B.R(k))+raw[16:24]+d
    body=b'GRUP'+struct.pack('<I4sIII',len(b)+24,b'WEAP',0,0,0)+b
    h=sub('HEDR',struct.pack('<fII',1.0,len(o)+1,0x800))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',about.encode()+b'\0')
    for p in need: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    data=b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body
    open(WORK+'/names/'+me,'wb').write(data)
    # read it back: every record must differ from the one copied in its name and nothing else, once form IDs are resolved
    i=48+len(h);bad=[];n=0;names_=[m.lower() for m in need]
    while i<len(data):
        size,flags,form=struct.unpack_from('<III',data,i+4);d=data[i+24:i+24+size];i+=24+size;n+=1
        k=(need[form>>24],form&0xffffff)
        p=picked[k][0]
        old=list(subs(picked[k][2]));new=list(subs(d))
        if [t for t,_ in old]!=[t for t,_ in new]: bad.append((k,'fields'));continue
        for (t,x),(_,y) in zip(old,new):
            if t in(b'FULL',b'DESC') or x==y: continue
            # only the master byte of a form ID may differ, and it must name the same plugin
            if len(x)!=len(y) or not all(y[i_]<len(names_) and key(p,x[i_]<<24)[0].lower()==names_[y[i_]] for i_ in range(len(x)) if x[i_]!=y[i_]): bad.append((k,t))
    print(me,'guns',n,'masters',len(need),'test masters',[m for m in names_ if m in TEST],'problems',len(bad),bad[:5])
    assert not bad and n==len(o)
    return n
unnamed=[k for k in have if current(db['WEAP'][k][-1]) is None]
print('guns without a name of their own',len(unnamed),'guns missing',missing)
main={k:[r for r in db['WEAP'][k] if r[0].lower() not in TEST][-1] for k in have if any(r[0].lower() not in TEST for r in db['WEAP'][k])}
write(ME,main,'Gun names with their makers. Changes nothing but names. Load after every plugin that changes guns.')
write(DEV,{k:db['WEAP'][k][-1] for k in have if db['WEAP'][k][-1][0].lower() in TEST},'Gun names for the guns the test room plugin changes. Test only: untick with Gear Test.')
