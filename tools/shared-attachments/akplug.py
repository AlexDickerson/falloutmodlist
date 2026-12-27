"""IronManSharedAK.esp: the records of the parts shared between the AK pattern guns. Run aks.py first (models), then this."""
import gone
import os,sys
if os.environ.get('PYTHONHASHSEED')!='0': os.environ['PYTHONHASHSEED']='0';os.execv(sys.executable,[sys.executable]+sys.argv)
from aksheet import *
import json,recs,offs,furnplug as fp,shareplug as sp
from offs import center,zoom,stand
from recs import R,REFS,sub,cobj,props,pid
NAME='IronManSharedAK.esp'; ME=NAME.lower(); IDF='ak-ids.json'; IDS=json.load(open(IDF)) if os.path.exists(IDF) else {}
CUR=[None]; fp.reps=lambda h:[AK[CUR[0]]]
def nid(k):
    if k not in IDS: IDS[k]=max(list(IDS.values())+[0x7FF])+1; assert IDS[k]<=0xFFF
    return IDS[k]
def fl(p,fn,v): return ('',struct.pack('<B3xB3xH2x',1,fn,p)+struct.pack('<fff',v,0,0))
AIM={}; HOME={}
def middle(shapes):
    g=[q for q in shapes if q.part=='X' and q.name.startswith('MP9_red_dot_Glass')]      # the lens of a see-through scope
    if g: return (g[0].points.min(0)+g[0].points.max(0))/2,'lens'
    return center(shapes,'X')
def look(w,k,own,new=None):
    """reticle in the aiming eye's space, with the numbers of part own"""
    ps=dfl(w,k); parts_=ps+[own]; s=stand(w,[x for x in parts_ if O[x]['model']],'sighted'); assert s,(w,O[k]['full']); fov,off,at,nz=zoom(w,parts_)
    b=bld(w,k,[('X',new or mp(O[k]['model']))],nm); c,n=middle(b[0]); return s[0]@c+s[1]-off,fov,n
def aimall():
    for kind in('Side','Top'):
        for i,(dg,dk,new,same,t) in enumerate(DON[kind]):
            HOME[kind,i]=look(AK[dg],dk,dk)
            for g in OWN[kind]:
                if not ok(kind,g,DON[kind][i]): continue
                own=part(g,kind,OWN[kind][g]); v,fov,n=look(AK[g],own,own,new); h,_,mark=HOME[kind,i]; ref=look(AK[g],own,own)[0]; far=ref[1]
                # the gun's own reticle is on the view axis in the game. Where the computed aiming pose says otherwise (the Type 56: 2.7 below,
                # and its sights sat that much too high), the pose is off by that much
                if abs(ref[2])>.5:      # measured on the Type 56 in the game: x, z, and the eye 12.5 too close (window widths against the AK-47)
                    v=v-np.array([ref[0]-.11,12.5,ref[2]+.06]); far=look(AK['M'],part('M','Side',OWN['Side']['M']),part('M','Side',OWN['Side']['M']))[0][1]
                y=max(h[1],min(far,22. if mark!='lens' else h[1]*1.25))   # a dot stays about as far away as on the gun's own sight
                if g=='T' and 'EKP-8-18' in t: y=17.      # its own distance, 28, shows the window at 60 px on the Type 56 (about 100 elsewhere)
                AIM[g,kind,i]=(float(v[0]),float(v[1]-y),float(v[2]-.03),HOME[kind,i][1],fov)
OUT={'OMOD':{},'COBJ':{}}; LIST=[]; SKIP=[]
PRE=r'\[[^\]]*\] |(Muzzle|Sight|Scope|Stock|Grip|Magazine|Attachment) - '
def pre(own,kind):
    m=re.match(PRE,O[own]['full']); p=m.group(0) if m else ''
    return {'[Muzzle] ':'[Suppressor] ' }.get(p,p) if kind=='Supp' and own[0]=='zenit.esp' else p
def add(g,kind,own,dk,model,title,pl):
    if gone.skip(dk,own): return
    na=[k for k in FIT[AK[g]] if k in C and O[k]['ap']==O[own]['ap']]; assert not any(pid(q[1])==28 for q in pl)
    tag='%s_%s_%s'%(re.sub(r'\W','',g+W[AK[g]]['full']).lower(),kind,re.sub(r'\W+','',title)); me=(ME,nid('OMOD '+tag)); assert me not in OUT['OMOD'],tag; full=pre(own,kind)+title
    OUT['OMOD'][me]=fp.omodf(own,pl,model,full,'IronMan_AK_'+tag,kind in('Supp','Brake'),None if kind in('Stock','PGrip') else dk)
    OUT['COBJ'][(ME,nid('COBJ '+tag))]=cobj(sp.CO[next((k for k in [dk,own,*sorted(na)] if k in sp.CO and fp.costs(k)))],me,'IronMan_co_AK_'+tag); LIST.append((g,kind,me[1],full,model,own,dk))
def build():
    OUT['OMOD'].clear();OUT['COBJ'].clear();LIST.clear();SKIP.clear()
    for kind in OWN:
        for g in OWN[kind]:
            CUR[0]=g; fp._RNG.clear(); own=part(g,kind,OWN[kind][g])
            for i,d in enumerate(DON[kind]):
                dg,dk,new,same,title=d
                if not ok(kind,g,d): SKIP.append((g,title)) if dg[0]!=g[0] else 0; continue
                if kind in('Side','Top'):
                    x,y,z,home,fov=AIM[g,kind,i]; big=True   # the zoom of the sight itself: the Combined Arms AKM's own zoom record is empty
                    pl=[q for q in props(own) if not(big and pid(q[1])==49)]+[q for q in fp.mix(dk,own) if not fp.form(q) and pid(q[1]) not in {pid(a[1]) for a in props(own)}]+([fl(49,0,round(home,3))] if big else [])+[q for q in props(dk) if fp.form(q) and pid(q[1])==31 and kw(key(q[0],struct.unpack_from('<I',q[1],12)[0]))=='HasScope']+[fl(70+j,2,round(v,3)) for j,v in enumerate((x,y,z)) if abs(v)>=.0005]
                else:
                    pl=fp.mix(dk,own)
                    if kind!='Stock': pl=[q for q in pl if pid(q[1])!=fp.BASH]
                    if kind=='Stock' and not any(pid(q[1])==fp.BASH for q in pl): pl.append(fl(fp.BASH,1,fp.PLUS100))
                add(g,kind,own,dk,DON['T56'][new] if g=='T' and kind=='Stock' else new,title,pl)
    for h,hk,dk,new,title in DON['Mag']:
        CUR[0]=h; fp._RNG.clear(); cap=[q for q in props(dk if dk[0]!=AK['T'][0] else hk) if pid(q[1])==12]; assert len(cap)==1 and cap[0][1][4]==0; add(h,'Mag',hk,dk,new,title,[q for q in props(hk) if pid(q[1])!=12]+cap); CAPS.append((h,title,[sp_num(q) for q in cap],[sp_num(q) for q in props(hk) if pid(q[1])==12]))
CAPS=[]; sp_num=lambda q: (q[1][4],fp.num(q) if q[1][0]==1 else struct.unpack_from('<I',q[1],12)[0])
def write_esp(path):
    REFS.clear(); R.ix=None; REFS.add('fallout4.esm'); build(); order=[p for p in res if p in REFS]; assert not REFS-set(order)-{ME},REFS-set(order)
    R.ix={p:i for i,p in enumerate(order)}; R.ix[ME]=len(order); build(); body=b''; n=0
    for t in('OMOD','COBJ'):
        b=b''
        for k in sorted(OUT[t],key=lambda k:k[1]): raw,f,d=OUT[t][k]; b+=t.encode()+struct.pack('<III',len(d),f&~0x40000,R(k))+raw[16:20]+raw[20:24]+d; n+=1
        body+=b'GRUP'+struct.pack('<I4sIII',len(b)+24,t.encode(),0,0,0)+b; n+=1
    h=sub('HEDR',struct.pack('<fII',1.0,n,max(IDS.values())+1))+sub('CNAM',b'Claude for Alex\0')+sub('SNAM',b'Stocks, grips, muzzle devices, sights, lasers and magazines shared between the AK pattern guns. Needs its own models.\0')
    for p in order: h+=sub('MAST',info[p][0].encode('cp1252')+b'\0')+sub('DATA',b'\0'*8)
    open(path,'wb').write(b'TES4'+struct.pack('<IIIIHH',len(h),0x200,0,0,131,0)+h+body); return order
if __name__=='__main__':
    print('keywords',[kw(('fallout4.esm',x)) for x in(0x9f425,0x2095d,0x9430e,0x163054)]); aimall(); o=write_esp('/tmp/moda/'+NAME); json.dump(IDS,open(IDF,'w'),indent=0); pickle.dump((LIST,SKIP,AIM),open('/tmp/aklist.pkl','wb'))
    print('masters',o,{t:len(v) for t,v in OUT.items()},os.path.getsize('/tmp/moda/'+NAME)); print(Counter((x[1],x[0]) for x in LIST)); print('already there',SKIP); print(CAPS[:len(DON['Mag'])])
    for (kind,i),h in HOME.items(): print(kind,DON[kind][i][4],'home',np.round(h[0],2).tolist(),round(h[1],2),h[2][:18],{g:np.round(AIM[g,kind,i],2).tolist() for g in OWN[kind] if (g,kind,i) in AIM})
