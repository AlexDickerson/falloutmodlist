"""IronManSharedOthers.esp: the records of the parts shared with the guns outside the AR, pistol and AK sets. Run oth.py first (models), then this."""
import gone
import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
from oth import *
import json,recs,offs,furnplug as fp,shareplug as sp
from offs import center,zoom,stand
from recs import R,REFS,sub,cobj,props,pid
NAME='IronManSharedOthers.esp'; ME=NAME.lower(); IDF='others-ids.json'; IDS=json.load(open(IDF)) if os.path.exists(IDF) else {}
NEWD,PT=pickle.load(open('/tmp/oth.pkl','rb')); nm=aim.assemble.Models(*mo.paths,'/tmp/newo.zip','/tmp/newa.zip','/tmp/newmodels.zip')
CUR=[None]; fp.reps=lambda h:[GUN[CUR[0]]]
def nid(k):
    if k not in IDS: IDS[k]=max(list(IDS.values())+[0x7FF])+1; assert IDS[k]<=0xFFF
    return IDS[k]
def fl(p,fn,v): return ('',struct.pack('<B3xB3xH2x',1,fn,p)+struct.pack('<fff',v,0,0))
def middle(shapes):
    g=[q for q in shapes if q.part=='X' and q.name.startswith('MP9_red_dot_Glass')]
    if g: return (g[0].points.min(0)+g[0].points.max(0))/2,'lens'
    try: return center(shapes,'X')
    except IndexError:      # an own optic without a named reticle: only its distance counts, so its glass or body will do
        q=[s.points for s in shapes if s.part=='X' and re.search('(?i)glass|lens|retic|dot',s.name+' '+s.path) and len(s.points)] or [s.points for s in shapes if s.part=='X' and len(s.points)]; q=np.concatenate(q); return (q.min(0)+q.max(0))/2,'body'
def look(g,k,own,new=None):
    """reticle in the aiming eye's space, with the numbers of part own"""
    w=GUN[g]; parts_=dfl(g,k)+[own]; s=stand(w,[x for x in parts_ if O[x]['model']],'sighted'); assert s,(g,O[k]['full']); fov,off,at,nz=zoom(w,parts_)
    b=bld(g,k,[('X',new or mp(O[k]['model']))],nm); assert 'X' not in b[2]+b[3],(g,new); c,n=middle(b[0]); return s[0]@c+s[1]-off,fov,n
LNAME={'NXS 5.5-22x56mm':'Nightforce NXS 5.5-22x56','ATACR':'Nightforce ATACR 4-16x42','Mark 4 LR/T':'Leupold Mark 4 LR/T','Razor HD':'Vortex Razor HD Gen III','Hensoldt':'Hensoldt FF 4-16x56'}
SDON=[(n,k,m,sp.tidy(sp.short(O[k]['full'])).replace('Axion ','')) for n,k,m in sights()]+[(n,k,NEWD['long',k],LNAME[n]) for (n,f) in LONG for (t,k) in donors() if t=='long' and O[k]['model'].lower().endswith(f)]
HOM={}
for n,k,m,t in SDON:
    if k in offs.HOME: c,v,f,mark=offs.HOME[k]; HOM[n]=(v,max(f,1.),mark)
    else: v,f,mark=look('M200',k,k); assert mark!='body',n; HOM[n]=(v,f,mark)
has=lambda g,own,rx: any(re.search(rx,re.sub(r'^\[[^\]]*\] ','',O[x]['full'])) for x in FIT[GUN[g]] if x in C and O[x]['ap']==O[own]['ap'])
def wants(g,n):
    long_=n in dict(LONG)
    if long_: return g in PRECISE and (g,n[:3])!=('SV98','NXS')
    if g in FEW: return False
    if n in('BRAVO4','CQBSS'): return g in PRECISE+LMG
    return not(g in SHOT['SHOT'] and n=='HAMR')
OUT={'OMOD':{},'COBJ':{}}; LIST=[]; SKIP=[]; AIM={}
def pre(g,own):
    ks=[x for x in FIT[GUN[g]] if x in C and O[x]['ap']==O[own]['ap']]; c=Counter(next(iter(re.findall(r'^\[[^\]]*\] |^\w+ - ',O[x]['full'])),'') for x in ks); return c.most_common(1)[0][0]
def recipe(ks,me,edid):
    for k in ks:
        if k not in sp.CO or not fp.costs(k): continue
        try: return cobj(sp.CO[k],me,edid)
        except AssertionError: PASS.add(O[k]['full'])     # its recipe hangs on a global value
    raise Exception(edid)
PASS=set()
def add(g,kind,own,dk,model,title,pl,slots=False):
    if gone.skip(dk,hosts=[GUN[g]]): return
    na=[k for k in FIT[GUN[g]] if k in C and O[k]['ap']==O[own]['ap']]; assert not any(pid(q[1])==28 for q in pl)
    tag='%s_%s_%s'%(g.lower(),kind,re.sub(r'\W+','',title)); me=(ME,nid('OMOD '+tag)); assert me not in OUT['OMOD'],tag; full=pre(g,own)+title
    OUT['OMOD'][me]=fp.omodf(own,pl,model,full,'IronMan_Others_'+tag,slots,dk)
    OUT['COBJ'][(ME,nid('COBJ '+tag))]=recipe([dk,own,*sorted(na)],me,'IronMan_co_Others_'+tag); LIST.append((g,kind,me[1],full,model,own,dk))
def aimall():
    for g in SIGHT:
        own=owns(g); far=look(g,own,own)[0][1]; fown=min(max(zoom(GUN[g],dfl(g,own)+[own])[0],1.),1.5)
        for n,k,m,t in SDON:
            if not wants(g,n) or has(g,own,SAME.get(n) or re.escape(n)): SKIP.append((g,n)) if wants(g,n) else 0; continue
            v,_,mark=look(g,own,own,m); assert mark!='body',(g,n); h,hf,_=HOM[n]; dot=hf<2.2; y=max(min(h[1],far),min(far,22.),18.) if dot else h[1]; AIM[g,n]=(float(v[0]),float(v[1]-y),float(v[2]-.03),fown if dot else hf,mark,y,h[1])
MNAME={'muzsilencer01':'SA Schweigen DX','muzsilencer03':'FTAC Tridentcore','muzsilencer04':'SA MX-50','muzchoke01':'XTEN Full Choke','muzchoke03':'Bryson Improved Choke','muzcomp03':'OVL-70 Comp','muzflash01':'Flash Twist-90','muzmelee01':'Vulture Claw Breacher','mp5_suppressor_bss45':'BSS45 Suppressor','mp5_suppressor_osprey':'Osprey Suppressor','monolithic':'Monolithic Suppressor','compensator':'Compensator','breacher':'Breacher Device','supp_01':'MP5 Sound Suppressor','mixmuzz_2':'SOCOM Eliminator','soundguard':'DD Soundguard SG-30','qdc':'KAC 7.62 QDC','lantacdragon':'LANTAC Dragon'}
MSAME={'BSS45 Suppressor':'BSS','Osprey Suppressor':'Osprey','Compensator':'(?i)comp','XTEN Full Choke':'(?i)choke','Bryson Improved Choke':'(?i)improved choke','DD Soundguard SG-30':'(?i)soundguard','KAC 7.62 QDC':'QDC','Vulture Claw Breacher':'(?i)breacher'}
SUPONLY=('FAMAS','AUGCA','AUGA1','G36C','KREBS','MALYUK')   # their barrels end in a flash hider that only a suppressor covers
def muzzles(c):
    out=[(k,m,sp.tidy(sp.short(O[k]['full'])).replace('Muzzle Brake - ',''),sup) for k,m,sup in oldmuz(c)]
    for (t,k),m in NEWD.items():
        if t==c: n=MNAME[m.split('/')[-1][:-4]]; out.append((k,m,n,bool(re.search('(?i)uppres|Schweigen|Tridentcore|MX-50|Soundguard',n))))
    assert not [n for k,m,n,sup in out if silenced(k)!=sup],[(n,sup) for k,m,n,sup in out if silenced(k)!=sup]
    return out
def silenced(k): return any(q[1][0]==4 and pid(q[1])==31 and kw(key(q[0],struct.unpack_from('<I',q[1],12)[0]))=='HasSilencer' for q in props(k))
# When aiming, the game takes as many degrees off the field of view of the hands as off that of the world. With the list's 110 and 80 degrees nothing
# is left at about 5.3x, and beyond that the gun and the scope are drawn upside down (seen in the game at 8x and 10x). At 4x a scope still fits the screen.
ZMAX=99.      # no cap: the zoom hook (Engine Fixes) keeps high zooms upright
def build():
    OUT['OMOD'].clear();OUT['COBJ'].clear();LIST.clear()
    for g in SIGHT:
        CUR[0]=g; fp._RNG.clear(); own=owns(g)
        for n,dk,m,t in SDON:
            if (g,n) not in AIM: continue
            x,y,z,f,*_=AIM[g,n]; have={pid(a[1]) for a in props(own)}
            pl=[q for q in props(own) if pid(q[1]) not in(49,89)]+[q for q in fp.mix(dk,own) if not fp.form(q) and pid(q[1]) not in have|{89}]+[fl(49,0,round(min(f,ZMAX),3))]+[fl(70+j,2,round(v,3)) for j,v in enumerate((x,y,z)) if abs(v)>=.0005]
            add(g,'Sight',own,dk,m,t,pl)
    for c,gs in MUZ.items():
        for g in gs:
            CUR[0]=g; fp._RNG.clear(); nat_=[k for k in fits(g,'','muzz') if O[k]['ap']==O[ownm(g)]['ap']]; supp=[k for k in nat_ if silenced(k)]; loud=sorted([k for k in nat_ if not silenced(k) and props(k)],key=lambda k:not O[k]['lnam'])
            for dk,m,t,sup in muzzles(c):
                own=(supp or [None])[0] if sup else (loud or [None])[0]
                if own is None or (g in SUPONLY and not sup): SKIP.append((g,t,'no own '+('suppressor' if sup else 'brake'))); continue
                if dk[0]==GUN[g][0]: continue
                if has(g,own,MSAME.get(t) or re.escape(t)): SKIP.append((g,t)); continue
                pl=[q for q in fp.mix(dk,own) if pid(q[1])!=fp.BASH]; assert silenced_(pl)==sup,(g,t,O[own]['full'],sup); add(g,'Muzzle',own,dk,m,t,pl,True)
    import aks
    d=pickle.load(open('/tmp/aks.pkl','rb'))[0]['Vert']
    for g in GRP:
        CUR[0]=g; fp._RNG.clear(); own=owng(g)
        for dg,dk,m,same,t in d:
            if re.search('RK-[0146]',t) or dg=='M' and g=='SG552' or has(g,own,same): continue
            add(g,'Foregrip',own,dk,m,t,[q for q in fp.mix(dk,own) if pid(q[1])!=fp.BASH])
def silenced_(pl): return any(q[1][0]==4 and pid(q[1])==31 and kw(key(q[0],struct.unpack_from('<I',q[1],12)[0]))=='HasSilencer' for q in pl)
def write_esp(path):
    REFS.clear(); R.ix=None; REFS.add('fallout4.esm'); build(); order=[p for p in res if p in REFS]; assert not REFS-set(order)-{ME},REFS-set(order)
    R.ix={p:i for i,p in enumerate(order)}; R.ix[ME]=len(order); build(); body=b''; n=0
    for t in('OMOD','COBJ'):
        b=b''
        for k in sorted(OUT[t],key=lambda k:k[1]): raw,f,d=OUT[t][k]; b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:20]+raw[20:24]+d; n+=1
        body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b; n+=1
    h=sub('HEDR',struct.pack('<fII',1.0,n,max(IDS.values())+1))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Sights, long range scopes, muzzle devices and foregrips shared with the guns outside the AR, pistol and AK sets. Needs its own models.\0')
    for p in order: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body); return order
if __name__=='__main__':
    aimall(); o=write_esp(OUTO+NAME); json.dump(IDS,open(IDF,'w'),indent=0); pickle.dump((LIST,SKIP,AIM),open('/tmp/othlist.pkl','wb'))
    print('masters',len(o),o,{t:len(v) for t,v in OUT.items()},os.path.getsize(OUTO+NAME)); c=defaultdict(dict); [c[x[0]].update({x[1]:c[x[0]].get(x[1],0)+1}) for x in LIST]; print(dict(c)); print('skipped',SKIP); print('recipes passed over',PASS)
