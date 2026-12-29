"""IronManSharedPistols.esp: the records of the sights, muzzle devices, lights and lasers shared between the pistols.
Run pist.py first (models), then this."""
import gone
import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
from pistaim import *
import json,recs,furnplug as fp,shareplug as sp
from recs import R,REFS,sub,cobj,props,pid
NAME='IronManSharedPistols.esp'; ME=NAME.lower(); IDF='pistol-ids.json'; IDS=json.load(open(IDF)) if os.path.exists(IDF) else {}
CUR=[None]; fp.reps=lambda h:[WN[CUR[0]]]; fp._RNG.clear()
def nid(k):
    if k not in IDS: IDS[k]=max(list(IDS.values())+[0x7FF])+1; assert IDS[k]<=0xFFF
    return IDS[k]
CLOSE=22.  # reticle no nearer to the eye than this
AIM={}
def aimall():
    for h in H:
        first=solve(h,0)[0][1]; back=max(0.,CLOSE-first)
        for i in range(len(DON['Sight'])):
            z=solve(h,i); v=z[0]; assert not isinstance(v,str),(h,i,z)
            AIM[h,i]=(float(v[0]),-back,float(v[2])-.03)
def fl(p,fn,v): return ('',struct.pack('<B3xB3xH2x',1,fn,p)+struct.pack('<fff',v,0,0))
_pp=sp._pp
TT={('k','Ospray'):'Osprey 45K',('k','Ti-Rant'):'AAC Ti-Rant 45S',('e','Obsidian'):'Obsidian Suppressor',('h','Socom'):'MK23 SOCOM Suppressor',('e','Oil Filter$'):'Oil Filter Suppressor',('g','Gemtech'):'Gemtech Suppressor',('p','Lunar$'):'Gemtech Lunar 9',('p','Lunar Short'):'Gemtech Lunar 9 Short',('p','Aurora II$'):'Gemtech Aurora II',('p','Tundra'):'Gemtech Tundra',('p','Illusion9'):'Illusion 9 Suppressor',('p','Ryder9'):'Ryder 9 Ti2 Suppressor',('m','Monolithic'):'Monolithic Suppressor',('m','Muzzle Break'):'Muzzle Brake (MWII)',('c1','Heavy Compensator'):'Heavy Compensator',('k','SLR Synergy'):'SLR Synergy',
('p','Deltapoint'):'Leupold DeltaPoint',('p','SRO$'):'Trijicon SRO',('p','Docter'):'Docter Sight C',('p','Romeo 1 PRO'):'SIG Romeo 1 Pro',('p','Romeo 2$'):'SIG Romeo 2',('p','Romeo 2 Shroud'):'SIG Romeo 2, Shroud',('p','Romeo Zero'):'SIG Romeo Zero',('p','Romeo M17'):'SIG Romeo M17',('e','ACRO'):'Aimpoint ACRO',('h','407C'):'Holosun HS407C X2',('m','LP945'):'Cronen LP945 Mini Reflex',('m','G.I. Mini'):'G.I. Mini Reflex',('m','Solozero'):'Solozero Mini Reflex',
('k','APL$'):'Flashlight Inforce APL',('k','APLc'):'Flashlight Inforce APLc',('k','TLR-1'):'Flashlight Streamlight TLR-1',('k','TLR-7'):'Flashlight Streamlight TLR-7',('k','X300'):'Flashlight SureFire X300',('p','Foxtrot 2'):'Flashlight Foxtrot 2',('p','DBAL'):'Laser DBAL-PL',('p','Viridian'):'Laser Viridian C5L',('p','X400'):'Laser SureFire X400',('m','Tac Laser'):'Tac Laser',('m','5mW'):'5mW Laser'}
exec(src[src.index("# muzzle devices: gun"):src.index("BORE={")]); exec(src[src.index("LIT=["):src.index("# hosts. sight")])
SRC={'Sight':[(g,rx) for g,rx,a in SIGHT],'Supp':[(g,rx) for g,rx,c,s,m in MUZ if s],'Brake':[(g,rx) for g,rx,c,s,m in MUZ if not s],'Light':[(g,rx) for g,rx,l,m in LIT if not l],'Laser':[(g,rx) for g,rx,l,m in LIT if l]}
OUT={'OMOD':{},'COBJ':{}}; LIST=[]; SKIP=[]
def natives(h,ap): return sorted(k for k in FIT[WN[h]] if k in C and O[k]['ap']==ap)
def pre(ks,kind,own):
    c=Counter()
    for k in ks:
        m=re.match(r'\[[^\]]*\] |(Muzzle|Sight|Attachment|Scope|Underbarrel) - ',O[k]['full']); c[m.group(0) if m else '']+=1
    m=re.match(r'\[[^\]]*\] |(Muzzle|Sight|Attachment|Scope|Underbarrel) - ',O[own]['full']); return m.group(0) if m else c.most_common(1)[0][0]
def slots(h,kind,ap): 
    """a muzzle device of the Mk 23 offers the accessory slot; a laser's own settings are left out"""
    return kind in('Supp','Brake')
def build():
    OUT['OMOD'].clear();OUT['COBJ'].clear();LIST.clear();SKIP.clear()
    for h in H:
        CUR[0]=h; fp._RNG.clear()
        for kind in DON:
            o=own(h,kind) or (own(h,'Supp') if kind=='Brake' else own(h,'Light') if kind=='Laser' else [])
            if not o: continue
            o=o[0]; ap=O[o]['ap']; na=natives(h,ap)
            for i,((dh,dk,model,same,cal),sr) in enumerate(zip(DON[kind],SRC[kind])):
                t=TT.get(sr) or fp.CLEAN(O[dk]['full'])
                if dh==h or (cal==9 and H[h]['cal']==45) or gone.skip(dk,o): continue
                if any(re.search(same,re.sub(r'^\[[^\]]*\] ','',O[k]['full'])) for k in na): SKIP.append((h,t)); continue
                if kind=='Sight':
                    pl=list(props(o))+[q for q in fp.mix(dk,o) if not fp.form(q) and pid(q[1]) not in {pid(x[1]) for x in props(o)}]+[fl(70+j,2,round(AIM[h,i][j],3)) for j in range(3) if abs(AIM[h,i][j])>=.0005]
                elif kind=='Brake' and not own(h,'Brake'): pl=[q for q in fp.mix(dk,o) if not fp.form(q)]+[q for q in props(dk) if fp.form(q) and pid(q[1])==31 and kw(key(q[0],struct.unpack_from('<I',q[1],12)[0]))=='remapNode']
                else: pl=fp.mix(dk,o)
                assert not any(pid(q[1])==28 for q in pl),(h,t)
                tag='%s_%s_%s'%(W[WN[h]]['full'].split()[0].lower()+re.sub(r'\W','',WN[h][0].replace('.esp',''))+('%x'%WN[h][1]),kind,re.sub(r'\W+','',t)); me=(ME,nid('OMOD '+tag)); assert me not in OUT['OMOD'],tag
                full=pre(na,kind,o)+t; OUT['OMOD'][me]=only(h,fp.omodf(o,pl,model,full,'IronMan_Pistol_'+tag,slots(h,kind,ap),dk))
                OUT['COBJ'][(ME,nid('COBJ '+tag))]=cobj(sp.CO[next((k for k in [dk,o,*na] if k in sp.CO and fp.costs(k)))],me,'IronMan_co_Pistol_'+tag); LIST.append((h,kind,me[1],full,model,o,dk))
# the Sidearms pistols lend their suppressors to each other through one common keyword, so each gun would list the shared ones of all
ONE={'s9':'ma_ColtBeretta','sb':'ma_ColtBrowning'}
def only(h,rec):
    if h not in ONE: return rec
    raw,f,d=rec; k=next(k for k in W[WN[h]]['kw'] if kw(k)==ONE[h]); l=list(subs(d)); assert sum(t==b'MNAM' for t,_ in l)==1
    return raw,f,b''.join(sub(t,struct.pack('<I',R(k)) if t==b'MNAM' else x) for t,x in l)
def write_esp(path):
    REFS.clear(); R.ix=None; REFS.add('fallout4.esm'); build(); order=[p for p in res if p in REFS]; assert not REFS-set(order)-{ME},REFS-set(order)
    R.ix={p:i for i,p in enumerate(order)}; R.ix[ME]=len(order); build(); body=b''; n=0
    for t in('OMOD','COBJ'):
        b=b''
        for k in sorted(OUT[t],key=lambda k:k[1]): raw,f,d=OUT[t][k]; b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:20]+raw[20:24]+d; n+=1
        body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b; n+=1
    h=sub('HEDR',struct.pack('<fII',1.0,n,max(IDS.values())+1))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Sights, muzzle devices, lights and lasers shared between the pistols. Needs its own models.\0')
    for p in order: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body); return order
if __name__=='__main__':
    aimall(); o=write_esp('/tmp/modp/'+NAME); json.dump(IDS,open(IDF,'w'),indent=0); pickle.dump((LIST,SKIP,AIM),open('/tmp/pistlist.pkl','wb'))
    print('masters',o,{t:len(v) for t,v in OUT.items()},os.path.getsize('/tmp/modp/'+NAME)); print(Counter((x[0],x[1]) for x in LIST)); print('already there',SKIP)
    for h in H: print(h,'push back',-AIM[h,0][1],'height shifts',sorted({round(AIM[h,i][2],2) for i in range(16)})[::5])
    for l in LIST[::23]: print(l[0],l[3])
