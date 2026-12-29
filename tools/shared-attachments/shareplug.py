import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
from recs import *
import gone

import json
NAME='IronManSharedParts.esp'; ME=NAME.lower(); OUTDIR='/tmp/mod/'
IDS={k:v for k,v in json.load(open('shared-ids.json')).items()} if os.path.exists('shared-ids.json') else {}
def nid(k):
    if k not in IDS: IDS[k]=max(list(IDS.values())+[0x7FF])+1; assert IDS[k]<=0xFFF
    return IDS[k]
KWD={kw(k):k for k in db['KYWD'] if k[0]=='fallout4.esm'}
def fl(p,fn,v): return ('',struct.pack('<B3xB3xH2x',1,fn,p)+struct.pack('<fff',v,0,0))
def kwadd(name): return ('',struct.pack('<B3xB3xH2x',4,2,31)+b'KEYW'+struct.pack('<If',1,0),KWD[name])
_pp=packprop
def packprop(p,x): return x if p=='' else _pp(p,x)
def isma(q): 
    if pid(q[1])!=31: return False
    n=kw(key(q[0],struct.unpack_from('<I',q[1],12)[0])); return n.startswith('ma_') or n.lower().startswith('anims') or n=='dn_HasScope_IronSights'
def has(pl,name): return any(len(q)==2 and pid(q[1])==31 and q[0] and kw(key(q[0],struct.unpack_from('<I',q[1],12)[0]))==name for q in pl)
def omodx(k,pl,ap,ma,model,full,desc,edid):
    p,raw,dd,f=db['OMOD'][k][-1]; out=b''; x0=dict((t,x) for t,x in subs(dd)); r=O[k]['r']; ln=O[k]['lnam']
    D=x0[b'DATA']; n=len(r['slots']); i=24+4*n; j=i+4+8*r['k']
    assert not r['inc'],(O[k]['full'],'includes')
    y=struct.pack('<II',0,len(pl))+D[8:16]+P4(ap)+D[20:24-4]+struct.pack('<I',0) if 0 else struct.pack('<II',0,len(pl))+D[8:16]+P4(ap)+struct.pack('<I',0)+D[i:j]
    for q in pl: y+=q[1].replace(b'KEYW',P4(q[2])) if len(q)==3 else packprop(*q)
    for t,x in subs(dd):
        if t==b'EDID': x=edid.encode()+b'\0'
        elif t==b'FULL': x=full.encode()+b'\0'
        elif t==b'DESC': x=rawtext(p,x)+b'\0'
        elif t==b'MODL': x=model.encode()+b'\0'
        elif t==b'MODS': x=arr(p,x)
        elif t==b'MNAM': x=P4(ma)
        elif t==b'LNAM': x=P4(ln)
        elif t==b'DATA': x=y
        elif t not in(b'MODT',b'NAM1',b'FLTR',b'MODC',b'MODF'): raise Exception(t)
        out+=sub(t,x)
    return raw,f,out
CO={}
for ck,v in db['COBJ'].items():
    f=first(v[-1][2])
    if 'CNAM' in f and len(f['CNAM'])==4 and f['CNAM']!=b'\0'*4: CO.setdefault(key(v[-1][0],struct.unpack('<I',f['CNAM'])[0]),ck)
def short(n): 
    n=re.sub(r'^\[[^\]]*\]\s*','',n).replace('"',''); return re.sub(r'\s*(- Black( \((ER|TR)\))?|\(ER\)|w/ Riser)$','',n).strip()
def tidy(n): return {'SigSauer Romeo 3XL':'SIG Romeo 3XL','Delta Point':'Leupold DeltaPoint','CQBSS':'Leupold CQBSS','ACOG':'Trijicon ACOG','SpecterDR':'ELCAN SpecterDR','MRO':'Trijicon MRO','SRO':'Trijicon SRO','Silencercro Hybrid 46':'SilencerCo Hybrid 46','Silencerco Saker 556 ASR':'SilencerCo Saker 556 ASR','Suppressor AAC 5.56 w/ Cover Digital':'AAC 5.56 Suppressor, Digital Cover','Daniel Defense 32 Rnd':'Daniel Defense 32 Rnd'}.get(n,n)
def prefix(ks):
    c=Counter()
    for k in ks:
        m=re.match(r'\[[^\]]*\] |\w+ - ',O[k]['full']); c[m.group(0) if m else '']+=1
    return c.most_common(1)[0][0]
PLAN=[]  # (gun plugin, slot, kind, donor part, model, name, keyword props)
ROW=[]
def ap_of(g,name): return next(O[k]['ap'] for w in reps(g) for k in FIT[w] if O[k]['apn']==name)
def ma_of(g,ap): return Counter(O[k]['mk'][0] for w in reps(g) for k in FIT[w] if O[k]['ap']==ap and O[k]['mk']).most_common(1)[0][0]
def native_names(g,ap): return [O[k]['full'] for w in reps(g) for k in FIT[w] if O[k]['ap']==ap and k in C]
def add(g,slot,kind,k,m,pl,rx=None,own=False,ma=None):
    if gone.skip(k,hosts=[w for w in gone._offs().W if w[0]==g]): return
    ap=ap_of(g,slot); na=native_names(g,ap)
    if k[0]==g: return
    if rx and any(re.search(rx,re.sub(r'^\[[^\]]*\] ','',n)) for n in na): ROW.append((g,slot,kind,O[k]['full'],'already has it')); return
    ks=[x for w in reps(g) for x in FIT[w] if O[x]['ap']==ap and x in C]
    pre=prefix(ks) if ks else ('[Muzzle] ' if kind=='muzzle' else '')
    if 'uppress' in O[k]['full'] and any(O[x]['full'].startswith('[Suppressor] ') for x in ks): pre='[Suppressor] '
    full=pre+tidy(short(O[k]['full'])); tag='%s_%s_%s'%(re.sub(r'\W','',g.replace('.esp','')).lower(),re.sub('ap_|_','',slot),re.sub(r'\W+','',tidy(short(O[k]['full']))))
    me=(ME,nid('OMOD '+tag)); 
    OUT['OMOD'][me]=omodx(k,pl,ap,ma or ma_of(g,ap),m.replace('meshes/','').replace('/','\\'),full,None,'IronMan_Shared_'+tag); OUT['COBJ'][(ME,nid('COBJ '+tag))]=cobj(CO[k],me,'IronMan_co_Shared_'+tag); ROW.append((g,slot,kind,O[k]['full'],full))
OUT={'OMOD':{},'COBJ':{}}
SOL={}
def solve_all():
    for (g,slot),r in RAIL.items():
        w=reps(g)[1 if slot=='ap_M16_WZXM4_Scope' else 0]; nf=native(w,slot)
        for k,m,rx in S:
            z=solve(w,slot,k,m); assert isinstance(z,tuple),(g,slot,O[k]['full'],z)
            SOL[g,slot,k]=(z[0],nf if HOME[k][2]<2.2 else HOME[k][2])
def build():
    OUT['OMOD'].clear();OUT['COBJ'].clear();ROW.clear()
    for (g,slot),r in RAIL.items():
        for k,m,rx in S:
            d,f=SOL[g,slot,k]; pl=[q for q in props(k) if pid(q[1]) not in(49,70,71,72) and not isma(q)]
            if k not in OV: pl.append(fl(49,0,f))
            else: pl+= [q for q in props(k) if pid(q[1])==49]
            pl+=[fl(70+i,2,round(float(d[i]),3)) for i in range(3)]
            add(g,slot,'sight',k,NEW[m,'C-IM_Rail_'+SPACE[k[0]][0]],pl,rx)
    for g in THREAD:
        slot=next(O[k]['apn'] for w in reps(g) for k in FIT[w] if O[k]['apn'].endswith('Muzzle'))
        for k,m,rx,sp,sup in Mz:
            if g in SUPONLY and not sup: ROW.append((g,slot,'muzzle',O[k]['full'],'left out: fixed flash hider')); continue
            pl=[q for q in props(k) if not isma(q)]
            if not has(pl,'remapNode'): pl.append(kwadd('remapNode'))
            add(g,slot,'muzzle',k,NEW[m,'C-IM_Thread_'+sp],pl,rx)
    for g,slot in(('mk18.esp','ap_MK18_Mag'),('tactical acr.esp','ap_ACR_Mag')):
        for k,m in GD:
            n=short(O[k]['full']); rx=None
            if g=='mk18.esp' and k[0]=='tactical acr.esp' and re.search('PMAG|EMAG',n): ROW.append((g,slot,'mag',O[k]['full'],'already has it')); continue
            if re.search('Surefire 60',n): ROW.append((g,slot,'mag',O[k]['full'],'already has it')); continue
            add(g,slot,'mag',k,NEW.get((m,'mag'),m),[q for q in props(k) if not isma(q)],rx)
    magazines(); m16parts()
def magazines():
    """another gun's magazine body on this gun's own magazine, with everything else from its own part"""
    for g,n,k,dk,dm in magswap.todo():
        m=MAGNEW[g,n,dk]; cap=[q for q in props(dk) if pid(q[1])==12]; assert len(cap)==1
        add(g,O[k]['apn'],'mag',dk,m,[q for q in props(k) if pid(q[1])!=12]+cap,ma=O[k]['mk'][0])
    # the plain muzzle of the MWR M4A1 has no recipe, so a shared one couldn't come off again
    if 'mwr_m4a1.esp' not in gone.WHOLE: OUT['COBJ'][(ME,nid('COBJ mwr_m4a1 plain muzzle'))]=cobj(('mwiim4.esp',50),('mwr_m4a1.esp',153),'IronMan_co_Shared_mwr_m4a1_PlainMuzzle')
MAGNEW={}
def magmodels():
    for g,n,k,dk,dm in magswap.todo():
        a,_=magswap.swap(mp(O[k]['model']),dm); new='meshes/ironman/shared/mags/%s/%d_%s'%(g.replace('.esp',''),n,dm.split('/')[-1]); put(new,a,mp(O[k]['model'])); MAGNEW[g,n,dk]=new
import magswap
M16=('wzxm4.esp',510); LOWER={}
def m16parts():
    """the M16's own optics move down with the rail, by the same amount in the eye's space, so their picture stays. The Ironsights get the
    carry handle. Everything else is the winning record"""
    if M16[0] in gone.WHOLE: return
    import flat
    ws=[k for k in db['OMOD'] if k[0]=='wzxm4.esp' and O[k]['apn']=='ap_M16_WZXM4_Scope' and O[k]['model']]
    if not LOWER: s=stand(M16,hostbuild(M16,'ap_M16_WZXM4_Scope'),'sighted'); LOWER['v']=s[0]@np.array([0,0,flat.UP-flat.OLD])
    for k in ws:
        iron=O[k]['full'].endswith('Ironsights'); pl=list(props(k)); v=LOWER['v']
        if not iron:
            for ax in range(3):
                if abs(v[ax])<.0005: continue
                j=[i for i,q in enumerate(pl) if pid(q[1])==70+ax]; assert len(j)<2
                if j: q=pl[j[0]]; assert q[1][0]==1 and q[1][4]==2,O[k]['full']; pl[j[0]]=(q[0],q[1][:12]+struct.pack('<f',struct.unpack_from('<f',q[1],12)[0]+v[ax])+q[1][16:],*q[2:])
                else: pl.append(fl(70+ax,2,float(v[ax])))
        m=flat.HANDLE if iron else M16NEW[mp(O[k]['model'])]
        p,raw,dd,f=db['OMOD'][k][-1]; r=O[k]['r']; assert not r['inc']; out=b''
        for t,x in subs(dd):
            if t==b'MODT': continue
            if t==b'MODL': x=m.replace('meshes/','').replace('/','\\').encode()+b'\0'
            elif t in(b'FULL',b'DESC'): x=rawtext(p,x)+b'\0'
            elif t in(b'MNAM',b'FNAM',b'MODS'): x=arr(p,x)
            elif t==b'LNAM': x=m4(p,x)
            elif t==b'DATA':
                n=len(r['slots']); i=24+4*n; j=i+4+8*r['k']
                y=struct.pack('<II',0,len(pl))+x[8:16]+m4(p,x[16:20])+struct.pack('<I',n)+arr(p,x[24:24+4*n])+x[i:j]
                for q in pl: y+=packprop(*q)
                x=y
            elif t not in(b'EDID',b'NAM1',b'FLTR',b'MODC',b'MODF'): raise Exception(t)
            out+=sub(t,x)
        OUT['OMOD'][k]=(raw,f,out); ROW.append(('wzxm4.esp','ap_M16_WZXM4_Scope','own part',O[k]['full'],m))
def write_esp(path):
    order=[p for p in res if p in REFS]; assert not REFS-set(order)-{ME},REFS-set(order)
    R.ix={p:i for i,p in enumerate(order)}; R.ix[ME]=len(order); build(); body=b''; n=0
    for t in('OMOD','COBJ'):
        b=b''
        for k in sorted(OUT[t],key=lambda k:k[1]): raw,f,d=OUT[t][k]; b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:20]+raw[20:24]+d; n+=1
        body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b; n+=1
    h=sub('HEDR',struct.pack('<fII',1.0,n,max(IDS.values())+1))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Sights, muzzle devices and magazines shared between the AR-pattern guns. Needs its own models.\0')
    for p in order: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body); return order
if __name__=='__main__':
    solve_all(); REFS.add('fallout4.esm'); magmodels(); build(); write(); o=write_esp(OUTDIR+NAME)
    json.dump(IDS,open('shared-ids.json','w'),indent=0); pickle.dump((SOL,ROW),open('/tmp/sol.pkl','wb'))
    print('masters',o); print({t:len(v) for t,v in OUT.items()},os.path.getsize(OUTDIR+NAME)); c=Counter((r[0],r[1],r[2],'new' if r[4] not in('already has it','left out: fixed flash hider') else r[4]) for r in ROW)
    for k,v in sorted(c.items()): print(k,v)
